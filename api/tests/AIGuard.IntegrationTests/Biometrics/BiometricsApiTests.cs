using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Security.Cryptography;
using AIGuard.Application.Abstractions;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using AIGuard.Infrastructure.Security;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using static AIGuard.IntegrationTests.Biometrics.BiometricTestHelpers;

namespace AIGuard.IntegrationTests.Biometrics;

/// <summary>Biyometrik uçların HTTP davranışı; görüntü servisi sahte.</summary>
public class BiometricsApiTests(PostgresFixture fx) : IClassFixture<PostgresFixture>
{
    private WebApplicationFactory<Program> Factory(FakeFaceService? faces = null) =>
        new TestApi(fx).Factory.WithWebHostBuilder(b =>
        {
            b.UseSetting(AesGcmFieldEncryptor.KeySetting, Convert.ToBase64String(RandomNumberGenerator.GetBytes(32)));
            b.ConfigureTestServices(s =>
            {
                s.AddSingleton<IFaceService>(faces ?? new FakeFaceService());
                s.AddSingleton<IEvidenceStore, MemoryEvidenceStore>();
            });
        });

    private static HttpClient As(WebApplicationFactory<Program> factory, User user)
    {
        var client = factory.CreateClient();
        var token = factory.Services.GetRequiredService<ITokenService>().CreateAccessToken(user).Token;
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
        return client;
    }

    private static MultipartFormDataContent PhotoForm(byte[] photo)
    {
        var file = new ByteArrayContent(photo);
        file.Headers.ContentType = new MediaTypeHeaderValue("image/jpeg");
        return new MultipartFormDataContent { { file, "photo", "foto.jpg" } };
    }

    private static Task<HttpResponseMessage> GiveConsentAsync(HttpClient candidate, string version = ConsentText.CurrentBiometricVersion) =>
        candidate.PostAsJsonAsync("/api/me/biometric-consent", new { textVersion = version });

    private async Task<User> AdminAsync()
    {
        await using var db = fx.CreateContext();
        var admin = TestData.UserWithRole(UserRole.Admin);
        db.Users.Add(admin);
        await db.SaveChangesAsync();
        return admin;
    }

    /// <summary>Kayıt fotoğrafını yönetici yüklüyor (ekip kararı 30 Kasım).</summary>
    private async Task<HttpResponseMessage> UploadAsync(WebApplicationFactory<Program> factory, Guid candidateId, byte[]? photo = null) =>
        await As(factory, await AdminAsync()).PostAsync($"/api/users/{candidateId}/photo", PhotoForm(photo ?? Jpeg()));

    private static MultipartFormDataContent FramesForm()
    {
        var form = new MultipartFormDataContent();
        foreach (var (frame, i) in Frames().Select((f, i) => (f, i)))
        {
            form.Add(new ByteArrayContent(frame), "frames", $"kare{i}.jpg");
        }

        return form;
    }

    private async Task<(Guid SessionId, User Candidate)> PendingAsync()
    {
        await using var db = fx.CreateContext();
        var session = await PendingSessionAsync(db, SessionState.ConsentPending, enrolled: false);
        return (session.Id, await db.Users.AsNoTracking().SingleAsync(u => u.Id == session.CandidateId));
    }

    [SkippableFact]
    public async Task Candidate_consents_admin_uploads_photo_and_candidate_passes_verification()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var (sessionId, candidate) = await PendingAsync();
        var factory = Factory();
        var client = As(factory, candidate);

        var biometricConsent = await GiveConsentAsync(client);
        var upload = await UploadAsync(factory, candidate.Id);
        var consent = await client.PostAsJsonAsync($"/api/sessions/{sessionId}/consent",
            new { accepted = true, textVersion = ConsentText.InitialSessionVersion });

        // Ajan adımı Y1'in uçlarıyla; burada doğrudan doğrulama adımına geçiriliyor.
        await using (var db = fx.CreateContext())
        {
            await db.ExamSessions.Where(s => s.Id == sessionId)
                .ExecuteUpdateAsync(u => u.SetProperty(s => s.State, SessionState.IdentityVerification));
        }

        var verify = await client.PostAsync($"/api/sessions/{sessionId}/verify", FramesForm());

        Assert.Equal(HttpStatusCode.NoContent, biometricConsent.StatusCode);
        Assert.Equal(HttpStatusCode.NoContent, upload.StatusCode);
        Assert.Equal(HttpStatusCode.OK, consent.StatusCode);
        Assert.Equal(HttpStatusCode.OK, verify.StatusCode);
        Assert.Contains("InProgress", await verify.Content.ReadAsStringAsync());
    }

    [SkippableFact]
    public async Task Biometric_status_follows_upload_and_withdrawal()
    {
        // UI1: "Sınavlarım" uyarısı ve kayıt fotoğrafı ekranı bu uçtan okuyor; vektör dönmemeli.
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var (_, candidate) = await PendingAsync();
        var factory = Factory();
        var client = As(factory, candidate);
        User reviewer;
        await using (var db = fx.CreateContext())
        {
            reviewer = TestData.UserWithRole(UserRole.Reviewer);
            db.Users.Add(reviewer);
            await db.SaveChangesAsync();
        }

        var before = await client.GetFromJsonAsync<Application.Biometrics.BiometricStatus>("/api/me/biometric");
        await GiveConsentAsync(client);
        var consented = await client.GetFromJsonAsync<Application.Biometrics.BiometricStatus>("/api/me/biometric");
        await UploadAsync(factory, candidate.Id);
        var afterResponse = await client.GetAsync("/api/me/biometric");
        var afterJson = await afterResponse.Content.ReadAsStringAsync();
        var after = await afterResponse.Content.ReadFromJsonAsync<Application.Biometrics.BiometricStatus>();
        await client.DeleteAsync("/api/me/biometric-consent");
        var withdrawn = await client.GetFromJsonAsync<Application.Biometrics.BiometricStatus>("/api/me/biometric");
        var asReviewer = await As(factory, reviewer).GetAsync("/api/me/biometric");

        Assert.False(before!.Enrolled);
        Assert.False(before.ConsentGiven);
        Assert.True(consented!.ConsentGiven);
        Assert.False(consented.Enrolled);
        Assert.True(after!.Enrolled);
        Assert.NotNull(after.EnrolledAt);
        Assert.Equal(ConsentText.CurrentBiometricVersion, after.ConsentTextVersion);
        Assert.Equal("no-store", afterResponse.Headers.CacheControl?.ToString());
        Assert.DoesNotContain("vector", afterJson, StringComparison.OrdinalIgnoreCase);
        Assert.False(withdrawn!.Enrolled);
        Assert.False(withdrawn.ConsentGiven);
        Assert.Equal(HttpStatusCode.Forbidden, asReviewer.StatusCode);
    }

    [SkippableFact]
    public async Task Requests_without_consent_or_with_bad_input_are_rejected()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var (sessionId, candidate) = await PendingAsync();
        var factory = Factory();
        var client = As(factory, candidate);

        var noConsent = await UploadAsync(factory, candidate.Id);
        var oldText = await GiveConsentAsync(client, "kvkk-biometric-v0");
        await GiveConsentAsync(client);
        var notImage = await UploadAsync(factory, candidate.Id, "<svg></svg>"u8.ToArray());
        var unknownUser = await UploadAsync(factory, Guid.NewGuid());
        var missingAnswer = await client.PostAsJsonAsync($"/api/sessions/{sessionId}/consent", new { textVersion = "x" });

        Assert.Equal(HttpStatusCode.Conflict, noConsent.StatusCode);
        Assert.Contains("rıza vermedi", await noConsent.Content.ReadAsStringAsync());
        Assert.Equal(HttpStatusCode.BadRequest, oldText.StatusCode);
        Assert.Equal(HttpStatusCode.BadRequest, notImage.StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, unknownUser.StatusCode);
        Assert.Equal(HttpStatusCode.BadRequest, missingAnswer.StatusCode); // eksik alan oturumu iptal etmiyor
    }

    [SkippableFact]
    public async Task Rejected_photo_tells_the_admin_what_to_fix()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var (_, candidate) = await PendingAsync();
        var faces = new FakeFaceService { EnrollResult = FaceEnrollResult.Rejection(FaceIssue.MultipleFaces) };
        var factory = Factory(faces);
        await GiveConsentAsync(As(factory, candidate));

        var response = await UploadAsync(factory, candidate.Id);

        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        Assert.Contains("yalnızca aday olmalı", await response.Content.ReadAsStringAsync());
    }

    [SkippableFact]
    public async Task Vision_outage_returns_503_and_is_not_counted_against_the_candidate()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var (sessionId, candidate) = await PendingAsync();
        var faces = new FakeFaceService();
        var factory = Factory(faces);
        var client = As(factory, candidate);
        await GiveConsentAsync(client);
        await UploadAsync(factory, candidate.Id);

        faces.Unavailable = true;
        var upload = await UploadAsync(factory, candidate.Id); // yeniden yükleme, rıza adımında
        await using (var db = fx.CreateContext())
        {
            await db.ExamSessions.Where(s => s.Id == sessionId)
                .ExecuteUpdateAsync(u => u.SetProperty(s => s.State, SessionState.IdentityVerification));
        }

        var verify = await client.PostAsync($"/api/sessions/{sessionId}/verify", FramesForm());

        Assert.Equal(HttpStatusCode.ServiceUnavailable, upload.StatusCode);
        Assert.Equal(HttpStatusCode.ServiceUnavailable, verify.StatusCode);
        await using (var db = fx.CreateContext())
        {
            var session = await db.ExamSessions.AsNoTracking().SingleAsync(s => s.Id == sessionId);
            Assert.Equal(0, session.VerificationAttempts);
            Assert.Equal(SessionState.IdentityVerification, session.State);
        }
    }

    [SkippableFact]
    public async Task Only_the_session_owner_uses_session_endpoints_and_only_admins_upload_photos()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var factory = Factory();
        var (sessionId, _) = await PendingAsync();
        var (_, otherCandidate) = await PendingAsync();
        var reviewer = TestData.Candidate();
        reviewer.Role = UserRole.Reviewer;
        await using (var db = fx.CreateContext())
        {
            db.Users.Add(reviewer);
            await db.SaveChangesAsync();
        }

        var anonymous = await factory.CreateClient().PostAsJsonAsync("/api/me/biometric-consent", new { textVersion = ConsentText.CurrentBiometricVersion });
        var asReviewer = await As(factory, reviewer).PostAsJsonAsync("/api/me/biometric-consent", new { textVersion = ConsentText.CurrentBiometricVersion });
        var candidateUploads = await As(factory, otherCandidate).PostAsync($"/api/users/{otherCandidate.Id}/photo", PhotoForm(Jpeg()));
        var foreignSession = await As(factory, otherCandidate).PostAsJsonAsync($"/api/sessions/{sessionId}/consent",
            new { accepted = false });

        Assert.Equal(HttpStatusCode.Unauthorized, anonymous.StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, asReviewer.StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, candidateUploads.StatusCode); // aday kendi fotoğrafını yükleyemiyor
        Assert.Equal(HttpStatusCode.NotFound, foreignSession.StatusCode); // başkasının oturumunu iptal edemiyor
    }
}
