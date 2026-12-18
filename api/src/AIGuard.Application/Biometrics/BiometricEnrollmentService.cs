using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.ConsentTexts;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using AIGuard.Domain.Sessions;
using Microsoft.EntityFrameworkCore;

namespace AIGuard.Application.Biometrics;

public enum EnrollStatus
{
    Enrolled,

    /// <summary>Aday biyometrik açık rıza vermedi ya da geri aldı (FR-04, FR-05).</summary>
    ConsentRequired,

    /// <summary>Dosya boş, çok büyük ya da JPEG/PNG/WebP değil.</summary>
    InvalidImage,

    /// <summary>Görüntü servisi fotoğrafı reddetti; neden <see cref="EnrollResult.FaceIssue"/>'da.</summary>
    NoUsableFace,

    /// <summary>Kullanıcı yok, pasif ya da aday değil.</summary>
    NotCandidate,

    /// <summary>Doğrulaması yapılmış ya da süren bir oturum varken referans değiştirilemez.</summary>
    SessionActive,
}

/// <param name="FaceIssue">Fotoğraf reddedildiyse görüntü servisinin verdiği neden (<see cref="Abstractions.FaceIssue"/>).</param>
public sealed record EnrollResult(EnrollStatus Status, string? FaceIssue = null);

public enum ConsentGrantStatus
{
    Granted,

    /// <summary>Adayın onayladığı metin güncel sürüm değil (K-32).</summary>
    VersionMismatch,

    /// <summary>Kullanıcı yok, pasif ya da aday değil.</summary>
    NotCandidate,
}

public sealed record WithdrawResult(bool UserFound, int CancelledSessions);

/// <summary><c>GET /api/me/biometric</c> yanıtı (UI1).</summary>
/// <param name="ConsentGiven">Geri alınmamış biyometrik açık rıza var; yönetici fotoğrafı ancak bu durumda yükleyebilir.</param>
/// <param name="ConsentTextVersion">Şablon varsa bağlı olduğu rızanın, yoksa geçerli rızanın metin sürümü.</param>
public sealed record BiometricStatus(bool Enrolled, DateTimeOffset? EnrolledAt, string? ConsentTextVersion, bool ConsentGiven = false);

public sealed class BiometricEnrollmentService(
    IAppDbContext db,
    IFaceService faces,
    IFieldEncryptor encryptor,
    TimeProvider clock)
{
    // Doğrulaması geçmiş ya da geçmek üzere olan oturumlar. Bu sırada referans değişirse aday
    // sınavın ortasında başka birinin fotoğrafını yükleyip yeniden girişte onunla doğrulanabilir.
    private static readonly SessionState[] StatesLockingReference =
        [SessionState.IdentityVerification, SessionState.InProgress, SessionState.PermissionPending, SessionState.Disconnected];

    private static readonly SessionState[] ClosedStates = [.. SessionStateMachine.Closed];

    /// <summary>
    /// Adayın kayıt fotoğrafı (yüz şablonu) ve biyometrik rızası (UI1). Vektör ve fotoğraf dönmüyor; yalnızca durum,
    /// oluşturulma zamanı ve rıza metninin sürümü.
    /// </summary>
    public async Task<BiometricStatus> GetStatusAsync(Guid userId, CancellationToken ct = default)
    {
        var template = await db.ReferenceFaceTemplates.AsNoTracking()
            .Where(t => t.UserId == userId)
            .Select(t => new { t.CreatedAt, t.ConsentRecord.TextVersion })
            .SingleOrDefaultAsync(ct);
        var consent = await ActiveConsentQuery(userId).Select(c => c.TextVersion).FirstOrDefaultAsync(ct);

        return template is null
            ? new BiometricStatus(false, null, consent, consent is not null)
            : new BiometricStatus(true, template.CreatedAt, template.TextVersion, consent is not null);
    }

    /// <summary>Şifreli vektörü sahibine bağlayan bağlam (bkz. <see cref="IFieldEncryptor"/>).</summary>
    public static string TemplateContext(Guid userId) => $"face-template:{userId:N}";

    /// <summary>
    /// Adayın biyometrik açık rızası (FR-04). Rıza adaydan alınıyor; kayıt fotoğrafını yönetici yüklüyor ve ancak
    /// geri alınmamış bir rıza varsa yükleyebiliyor. Aynı metne ikinci kez rıza verilmesi zararsız (yeni kayıt açılmaz).
    /// </summary>
    public async Task<ConsentGrantStatus> GrantConsentAsync(Guid userId, string? textVersion, CancellationToken ct = default)
    {
        // Aday güncel metni görmüş olmalı; metin yeni sürümle değiştiyse eski sürümle rıza alınmıyor (K-32).
        if (!await db.IsCurrentVersionAsync(ConsentType.Biometric, textVersion, ct))
        {
            return ConsentGrantStatus.VersionMismatch;
        }

        if (!await IsActiveCandidateAsync(userId, ct))
        {
            return ConsentGrantStatus.NotCandidate;
        }

        // Aynı anda gelen iki istek iki ayrı rıza kaydı açmasın; geri almayla da sıraya giriyor.
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        await db.LockUserAsync(userId, ct);
        if (await ActiveConsentQuery(userId).AnyAsync(c => c.TextVersion == textVersion, ct))
        {
            return ConsentGrantStatus.Granted;
        }

        var now = clock.GetUtcNow();
        var record = new ConsentRecord { UserId = userId, Type = ConsentType.Biometric, TextVersion = textVersion!, GrantedAt = now };
        db.ConsentRecords.Add(record);
        db.AuditLogs.Add(new AuditLog
        {
            ActorUserId = userId,
            Action = "consent.grant",
            TargetType = nameof(User),
            TargetId = userId,
            NewValue = JsonSerializer.Serialize(new { type = nameof(ConsentType.Biometric), textVersion }),
            OccurredAt = now,
        });
        await db.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        return ConsentGrantStatus.Granted;
    }

    /// <summary>
    /// Yöneticinin yüklediği kayıt fotoğrafından yüz şablonu oluşturur. Şablon adayın en son verdiği, geri alınmamış
    /// biyometrik rızaya bağlanıyor; rıza yoksa fotoğraf görüntü servisine hiç gitmiyor.
    /// </summary>
    /// <remarks>
    /// Fotoğraf yalnızca görüntü servisine iletiliyor; veritabanına ya da diske yazılmıyor ve
    /// servis yanıt verdikten sonra dizi sıfırlanıyor. Saklanan tek şey şifreli vektör.
    /// </remarks>
    public async Task<EnrollResult> EnrollAsync(Guid actorUserId, Guid candidateId, byte[] photo, CancellationToken ct = default)
    {
        try
        {
            return await EnrollCoreAsync(actorUserId, candidateId, photo, ct);
        }
        finally
        {
            Array.Clear(photo);
        }
    }

    private async Task<EnrollResult> EnrollCoreAsync(Guid actorUserId, Guid candidateId, byte[] photo, CancellationToken ct)
    {
        if (!ImageFile.IsAcceptable(photo, ImageFile.MaxPhotoBytes))
        {
            return new(EnrollStatus.InvalidImage);
        }

        if (!await IsActiveCandidateAsync(candidateId, ct))
        {
            return new(EnrollStatus.NotCandidate);
        }

        var consentRecord = await ActiveConsentQuery(candidateId).FirstOrDefaultAsync(ct);
        if (consentRecord is null)
        {
            return new(EnrollStatus.ConsentRequired);
        }

        if (await db.ExamSessions.AnyAsync(s => s.CandidateId == candidateId && StatesLockingReference.Contains(s.State), ct))
        {
            return new(EnrollStatus.SessionActive);
        }

        var enrolled = await faces.EnrollAsync(photo, ct);
        if (enrolled.Rejected)
        {
            return new(EnrollStatus.NoUsableFace, enrolled.Issue);
        }

        // İstemci zaten denetliyor; başka bir IFaceService uygulaması bozuk vektör dönerse de saklanmasın.
        if (!FaceVector.IsValid(enrolled.Vector))
        {
            throw new FaceServiceUnavailableException("Görüntü servisi geçersiz bir yüz vektörü döndü.");
        }

        // Görüntü servisi birkaç saniye sürebiliyor. Bu arada aday rızasını geri almış ya da sınava başlamış olabilir;
        // kontroller kullanıcı kilidi altında yeniden yapılıyor. Yoksa rızası geri alınmış adayın vektörü kaydedilir
        // (FR-05, KVKK) ya da referans sınav sırasında değişirdi (K-27).
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        await db.LockUserAsync(candidateId, ct);
        if (!await IsActiveCandidateAsync(candidateId, ct))
        {
            return new(EnrollStatus.NotCandidate);
        }

        if (!await db.ConsentRecords.AnyAsync(c => c.Id == consentRecord.Id && c.WithdrawnAt == null, ct))
        {
            return new(EnrollStatus.ConsentRequired);
        }

        if (await db.ExamSessions.AnyAsync(s => s.CandidateId == candidateId && StatesLockingReference.Contains(s.State), ct))
        {
            return new(EnrollStatus.SessionActive);
        }

        var now = clock.GetUtcNow();
        var encrypted = encryptor.Encrypt(FaceVector.ToBytes(enrolled.Vector!), TemplateContext(candidateId));
        var template = await db.ReferenceFaceTemplates.SingleOrDefaultAsync(t => t.UserId == candidateId, ct);
        if (template is null)
        {
            template = new ReferenceFaceTemplate { UserId = candidateId, EncryptedVector = encrypted.Ciphertext };
            db.ReferenceFaceTemplates.Add(template);
        }

        // Yeniden yüklemede aynı kayıt güncelleniyor (aday başına tek şablon, K-11).
        template.EncryptedVector = encrypted.Ciphertext;
        template.KeyVersion = encrypted.KeyVersion;
        template.ConsentRecordId = consentRecord.Id;
        template.CreatedAt = now;

        db.AuditLogs.Add(new AuditLog
        {
            ActorUserId = actorUserId,
            Action = "biometric.enroll",
            TargetType = nameof(ReferenceFaceTemplate),
            TargetId = template.Id,
            NewValue = JsonSerializer.Serialize(new { candidateId, consentTextVersion = consentRecord.TextVersion }),
            OccurredAt = now,
        });

        await db.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        return new(EnrollStatus.Enrolled);
    }

    private IQueryable<ConsentRecord> ActiveConsentQuery(Guid userId) =>
        db.ConsentRecords
            .Where(c => c.UserId == userId && c.Type == ConsentType.Biometric && c.WithdrawnAt == null)
            .OrderByDescending(c => c.GrantedAt);

    private Task<bool> IsActiveCandidateAsync(Guid userId, CancellationToken ct) =>
        db.Users.AnyAsync(u => u.Id == userId && u.IsActive && u.Role == UserRole.Candidate, ct);

    /// <summary>
    /// Biyometrik rızayı geri alır: rıza kayıtları kapatılır, yüz vektörü silinir ve açık oturumlar
    /// iptal edilir (FR-05). Tekrar çağrılması zararsız.
    /// </summary>
    /// <remarks>
    /// İptal, durum makinesinin izin verdiği oturumlarda yapılıyor (K-24): sınav öncesi bütün adımlar (rıza,
    /// eşleştirme, doğrulama; eşleştirme ve doğrulama K-62'de, S-23) ve sınav sırası. Sınav başlamadan iptal edilen
    /// oturumda hak kullanılmadığı için aday yeniden rıza verip fotoğrafı yüklenince yeni oturum açabiliyor.
    /// </remarks>
    public async Task<WithdrawResult> WithdrawConsentAsync(Guid userId, CancellationToken ct = default)
    {
        if (!await db.Users.AnyAsync(u => u.Id == userId, ct))
        {
            return new WithdrawResult(false, 0);
        }

        var now = clock.GetUtcNow();
        await using var transaction = await db.Database.BeginTransactionAsync(ct);

        // Aynı anda süren fotoğraf yüklemesi şablonu bu işlemden sonra yazamasın (EnrollCoreAsync aynı kilidi alıyor).
        await db.LockUserAsync(userId, ct);

        var consents = await db.ConsentRecords
            .Where(c => c.UserId == userId && c.Type == ConsentType.Biometric && c.WithdrawnAt == null)
            .ToListAsync(ct);
        foreach (var consent in consents)
        {
            consent.WithdrawnAt = now;
        }

        var template = await db.ReferenceFaceTemplates.SingleOrDefaultAsync(t => t.UserId == userId, ct);
        if (template is not null)
        {
            db.ReferenceFaceTemplates.Remove(template);
        }

        var sessionIds = await db.ExamSessions
            .Where(s => s.CandidateId == userId && !ClosedStates.Contains(s.State))
            .Select(s => s.Id)
            .ToListAsync(ct);

        var cancelled = 0;
        foreach (var sessionId in sessionIds)
        {
            // Aynı anda olay yazan ya da teslim eden istekle yarışmamak için satır kilitleniyor (K-18).
            await db.LockExamSessionAsync(sessionId, ct);
            var session = await db.ExamSessions.FirstAsync(s => s.Id == sessionId, ct);
            if (!SessionStateMachine.CanTransition(session.State, SessionState.Cancelled))
            {
                continue;
            }

            var oldState = session.State;
            session.TransitionTo(SessionState.Cancelled);
            session.EndedAt = now;
            cancelled++;

            db.AuditLogs.Add(new AuditLog
            {
                ActorUserId = userId,
                Action = "session.cancel",
                TargetType = nameof(ExamSession),
                TargetId = sessionId,
                OldValue = JsonSerializer.Serialize(new { state = oldState.ToString() }),
                NewValue = JsonSerializer.Serialize(new { state = nameof(SessionState.Cancelled), reason = "biometric-consent-withdrawn" }),
                OccurredAt = now,
            });
        }

        db.AuditLogs.Add(new AuditLog
        {
            ActorUserId = userId,
            Action = "consent.withdraw",
            TargetType = nameof(User),
            TargetId = userId,
            NewValue = JsonSerializer.Serialize(new
            {
                type = nameof(ConsentType.Biometric),
                templateDeleted = template is not null,
                cancelledSessions = cancelled,
            }),
            OccurredAt = now,
        });

        await db.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        return new WithdrawResult(true, cancelled);
    }
}
