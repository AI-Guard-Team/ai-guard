using AIGuard.Application.Abstractions;
using AIGuard.Application.Biometrics;
using AIGuard.Application.Sessions;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using Microsoft.EntityFrameworkCore;
using static AIGuard.IntegrationTests.Biometrics.BiometricTestHelpers;

namespace AIGuard.IntegrationTests.Biometrics;

public class BiometricEnrollmentServiceTests(PostgresFixture fx) : IClassFixture<PostgresFixture>
{
    private void RequireDb() => Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");

    [SkippableFact]
    public async Task Admin_photo_is_turned_into_an_encrypted_vector_bound_to_the_candidates_consent()
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var candidate = TestData.Candidate();
        var admin = TestData.UserWithRole(UserRole.Admin);
        db.Users.AddRange(candidate, admin);
        await db.SaveChangesAsync();
        var enrollment = Enrollment(db, new FakeFaceService());
        Assert.Equal(ConsentGrantStatus.Granted, await enrollment.GrantConsentAsync(candidate.Id, ConsentText.CurrentBiometricVersion));
        var photo = Jpeg();

        var status = await enrollment.EnrollAsync(admin.Id, candidate.Id, photo);

        var template = await db.ReferenceFaceTemplates.AsNoTracking().SingleAsync(t => t.UserId == candidate.Id);
        var consent = await db.ConsentRecords.AsNoTracking().SingleAsync(c => c.Id == template.ConsentRecordId);
        var plain = Encryptor.Decrypt(template.EncryptedVector, template.KeyVersion, BiometricEnrollmentService.TemplateContext(candidate.Id));

        Assert.Equal(EnrollStatus.Enrolled, status.Status);
        Assert.Equal(Vector(1), FaceVector.FromBytes(plain));
        Assert.Equal((candidate.Id, ConsentType.Biometric, ConsentText.CurrentBiometricVersion), (consent.UserId, consent.Type, consent.TextVersion));
        Assert.All(photo, b => Assert.Equal(0, b)); // ham fotoğraf bellekte de bırakılmıyor
        Assert.True(await db.AuditLogs.AnyAsync(a => a.Action == "biometric.enroll" && a.ActorUserId == admin.Id));
        Assert.True(await db.AuditLogs.AnyAsync(a => a.Action == "consent.grant" && a.ActorUserId == candidate.Id));
        Assert.True((await enrollment.GetStatusAsync(candidate.Id)) is { Enrolled: true, ConsentGiven: true });
    }

    [SkippableFact]
    public async Task Granting_the_same_consent_twice_opens_a_single_record()
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var candidate = TestData.Candidate();
        db.Users.Add(candidate);
        await db.SaveChangesAsync();
        var enrollment = Enrollment(db, new FakeFaceService());

        await enrollment.GrantConsentAsync(candidate.Id, ConsentText.CurrentBiometricVersion);
        await enrollment.GrantConsentAsync(candidate.Id, ConsentText.CurrentBiometricVersion);

        Assert.Equal(1, await db.ConsentRecords.CountAsync(c => c.UserId == candidate.Id));
        Assert.True((await enrollment.GetStatusAsync(candidate.Id)) is { Enrolled: false, ConsentGiven: true });
    }

    [SkippableTheory]
    [InlineData("kvkk-biometric-v0", UserRole.Candidate, ConsentGrantStatus.VersionMismatch)]
    // Eski metin (v1) artık güncel değil: yeni rıza ancak güncel metne verilebiliyor (K-54).
    [InlineData(ConsentText.InitialBiometricVersion, UserRole.Candidate, ConsentGrantStatus.VersionMismatch)]
    [InlineData(ConsentText.CurrentBiometricVersion, UserRole.Reviewer, ConsentGrantStatus.NotCandidate)]
    public async Task Consent_needs_the_current_text_and_a_candidate(string version, UserRole role, ConsentGrantStatus expected)
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var user = TestData.Candidate();
        user.Role = role;
        db.Users.Add(user);
        await db.SaveChangesAsync();

        Assert.Equal(expected, await Enrollment(db, new FakeFaceService()).GrantConsentAsync(user.Id, version));
        Assert.False(await db.ConsentRecords.AnyAsync(c => c.UserId == user.Id));
    }

    [SkippableTheory]
    [InlineData(false, true, UserRole.Candidate, EnrollStatus.ConsentRequired)]
    [InlineData(true, false, UserRole.Candidate, EnrollStatus.InvalidImage)]
    [InlineData(true, true, UserRole.Reviewer, EnrollStatus.NotCandidate)]
    public async Task Invalid_requests_never_reach_the_vision_service(bool consent, bool jpeg, UserRole role, EnrollStatus expected)
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var user = TestData.Candidate();
        var admin = TestData.UserWithRole(UserRole.Admin);
        db.Users.AddRange(user, admin);
        await db.SaveChangesAsync();
        var faces = new FakeFaceService();
        var enrollment = Enrollment(db, faces);
        if (consent)
        {
            await enrollment.GrantConsentAsync(user.Id, ConsentText.CurrentBiometricVersion);
        }

        user.Role = role;
        await db.SaveChangesAsync();
        var status = await enrollment.EnrollAsync(admin.Id, user.Id, jpeg ? Jpeg() : "GIF89a"u8.ToArray());

        Assert.Equal(expected, status.Status);
        Assert.Equal(0, faces.Calls);
        Assert.False(await db.ReferenceFaceTemplates.AnyAsync(t => t.UserId == user.Id));
    }

    [SkippableFact]
    public async Task Photo_cannot_be_uploaded_after_consent_is_withdrawn()
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var candidate = TestData.Candidate();
        var admin = TestData.UserWithRole(UserRole.Admin);
        db.Users.AddRange(candidate, admin);
        await db.SaveChangesAsync();
        var faces = new FakeFaceService();
        var enrollment = Enrollment(db, faces);
        await enrollment.GrantConsentAsync(candidate.Id, ConsentText.CurrentBiometricVersion);
        await enrollment.WithdrawConsentAsync(candidate.Id);

        var status = await enrollment.EnrollAsync(admin.Id, candidate.Id, Jpeg());

        Assert.Equal(EnrollStatus.ConsentRequired, status.Status);
        Assert.Equal(0, faces.Calls);
    }

    [SkippableFact]
    public async Task Consent_withdrawn_while_the_photo_is_processed_leaves_no_vector()
    {
        // Görüntü servisi birkaç saniye sürüyor; aday bu sırada rızasını geri alırsa vektör yazılmamalı (FR-05, KVKK).
        RequireDb();
        await using var db = fx.CreateContext();
        var candidate = TestData.Candidate();
        var admin = TestData.UserWithRole(UserRole.Admin);
        db.Users.AddRange(candidate, admin);
        await db.SaveChangesAsync();
        var faces = new FakeFaceService();
        faces.DuringEnroll = async () =>
        {
            // Ayrı bağlantı: adayın kendi isteği.
            await using var other = fx.CreateContext();
            await Enrollment(other, new FakeFaceService()).WithdrawConsentAsync(candidate.Id);
        };
        var enrollment = Enrollment(db, faces);
        await enrollment.GrantConsentAsync(candidate.Id, ConsentText.CurrentBiometricVersion);

        var status = await enrollment.EnrollAsync(admin.Id, candidate.Id, Jpeg());

        Assert.Equal(EnrollStatus.ConsentRequired, status.Status);
        db.ChangeTracker.Clear();
        Assert.False(await db.ReferenceFaceTemplates.AnyAsync(t => t.UserId == candidate.Id));
        Assert.False(await db.AuditLogs.AnyAsync(a => a.Action == "biometric.enroll" && a.ActorUserId == admin.Id));
    }

    [SkippableFact]
    public async Task Exam_started_while_the_photo_is_processed_keeps_the_old_reference()
    {
        // Aynı arada aday doğrulama adımına geçerse referans sınavın ortasında değişmemeli (K-27).
        RequireDb();
        await using var db = fx.CreateContext();
        var session = await PendingSessionAsync(db, SessionState.AgentPairing);
        var before = await db.ReferenceFaceTemplates.AsNoTracking().SingleAsync(t => t.UserId == session.CandidateId);
        var faces = new FakeFaceService { EnrollResult = FaceEnrollResult.Ok(Vector(2)) };
        faces.DuringEnroll = async () =>
        {
            await using var other = fx.CreateContext();
            await other.ExamSessions.Where(s => s.Id == session.Id)
                .ExecuteUpdateAsync(u => u.SetProperty(s => s.State, SessionState.IdentityVerification));
        };

        var status = await Enrollment(db, faces).EnrollAsync(session.CandidateId, session.CandidateId, Jpeg());

        Assert.Equal(EnrollStatus.SessionActive, status.Status);
        db.ChangeTracker.Clear();
        var after = await db.ReferenceFaceTemplates.AsNoTracking().SingleAsync(t => t.UserId == session.CandidateId);
        Assert.Equal(before.EncryptedVector, after.EncryptedVector);
    }

    [SkippableFact]
    public async Task Photo_without_a_single_clear_face_stores_nothing()
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var candidate = TestData.Candidate();
        db.Users.Add(candidate);
        await db.SaveChangesAsync();
        var faces = new FakeFaceService { EnrollResult = FaceEnrollResult.Rejection(FaceIssue.MultipleFaces) };
        var enrollment = Enrollment(db, faces);
        await enrollment.GrantConsentAsync(candidate.Id, ConsentText.CurrentBiometricVersion);

        var status = await enrollment.EnrollAsync(candidate.Id, candidate.Id, Jpeg());

        Assert.Equal(new EnrollResult(EnrollStatus.NoUsableFace, FaceIssue.MultipleFaces), status);
        Assert.False(await db.ReferenceFaceTemplates.AnyAsync(t => t.UserId == candidate.Id));
    }

    [SkippableFact]
    public async Task Reference_photo_cannot_be_replaced_during_an_exam()
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var session = await PendingSessionAsync(db, SessionState.InProgress);

        var status = await Enrollment(db, new FakeFaceService { EnrollResult = FaceEnrollResult.Ok(Vector(2)) })
            .EnrollAsync(session.CandidateId, session.CandidateId, Jpeg());

        Assert.Equal(EnrollStatus.SessionActive, status.Status);
    }

    [SkippableFact]
    public async Task Withdrawing_consent_deletes_the_vector_and_cancels_open_sessions()
    {
        RequireDb();
        await using var db = fx.CreateContext();
        var running = await PendingSessionAsync(db, SessionState.InProgress);
        var candidateId = running.CandidateId;

        var result = await Enrollment(db, new FakeFaceService()).WithdrawConsentAsync(candidateId);
        await db.Entry(running).ReloadAsync();

        Assert.Equal(new WithdrawResult(true, 1), result);
        Assert.Equal(SessionState.Cancelled, running.State);
        Assert.False(await db.ReferenceFaceTemplates.AnyAsync(t => t.UserId == candidateId));
        Assert.True(await db.ConsentRecords.Where(c => c.UserId == candidateId).AllAsync(c => c.WithdrawnAt != null));
        Assert.True(await db.AuditLogs.AnyAsync(a => a.Action == "consent.withdraw" && a.TargetId == candidateId));
        Assert.True(await db.AuditLogs.AnyAsync(a => a.Action == "session.cancel" && a.TargetId == running.Id));
    }

    [SkippableTheory]
    [InlineData(SessionState.AgentPairing)]
    [InlineData(SessionState.IdentityVerification)]
    public async Task Withdrawal_before_the_exam_cancels_the_session_so_the_candidate_is_not_stuck(SessionState state)
    {
        // S-23 (K-62): önce bu adımlarda oturum kalıyordu; vektör silindiği için doğrulanamıyor, oturum doğrulama
        // adımında olduğu için yeni fotoğraf da yüklenemiyordu. Artık iptal ediliyor ve aday yeniden başlayabiliyor.
        RequireDb();
        await using var db = fx.CreateContext();
        var pending = await PendingSessionAsync(db, state);
        var admin = TestData.UserWithRole(UserRole.Admin);
        db.Users.Add(admin);
        await db.SaveChangesAsync();
        var enrollment = Enrollment(db, new FakeFaceService { EnrollResult = FaceEnrollResult.Ok(Vector(3)) });

        var result = await enrollment.WithdrawConsentAsync(pending.CandidateId);
        await db.Entry(pending).ReloadAsync();
        Assert.Equal(new WithdrawResult(true, 1), result);
        Assert.Equal(SessionState.Cancelled, pending.State);
        Assert.True(await db.AuditLogs.AnyAsync(a => a.Action == "session.cancel" && a.TargetId == pending.Id));

        // Aday fikrini değiştirdi: yeniden rıza, yönetici fotoğrafı yükleyebiliyor, sınav hakkı duruyor.
        Assert.Equal(ConsentGrantStatus.Granted, await enrollment.GrantConsentAsync(pending.CandidateId, ConsentText.CurrentBiometricVersion));
        Assert.Equal(EnrollStatus.Enrolled, (await enrollment.EnrollAsync(admin.Id, pending.CandidateId, Jpeg())).Status);
        var clock = TimeProvider.System;
        var restart = await new SessionService(db, Events.EventTestHelpers.Service(db, clock), clock).StartAsync(pending.ExamId, pending.CandidateId);
        Assert.Equal(StartSessionStatus.Created, restart.Status);
    }
}
