using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Agents;
using AIGuard.Application.Review;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using AIGuard.IntegrationTests.Biometrics;
using AIGuard.IntegrationTests.Sessions;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Time.Testing;
using static AIGuard.IntegrationTests.E2E.E2EFlow;

namespace AIGuard.IntegrationTests.E2E;

/// <summary>
/// 2. entegrasyon kontrol noktası (E5b): olaydan karara kadar akış uçtan uca, yalnızca HTTP üzerinden.
/// sınav → kamera, ses, tarayıcı ve ajan olayları → risk skoru → teslim → inceleme paneli → yanlış alarm → karar → rapor.
/// </summary>
/// <remarks>
/// <para>
/// Kartın senaryosu: aday telefon gösterir, konuşur, sekme değiştirir; ajan sanal makine bulur. Kare ve ses parçaları
/// gerçek uçlara (S4) gidiyor ve API'nin kendi kurallarından geçiyor (D4, D5: K-45, K-52); olayları API üretiyor.
/// Yalnızca görüntü servisinin cevabı sahte: Python servisi ayrı süreç, testte "karede telefon var", "parçada konuşma
/// var" ölçümünü test veriyor. Ajan sinyali gerçek imzayla gidiyor (Y2, Y3).
/// </para>
/// <para>
/// Saat sahte (<see cref="FakeTimeProvider"/>): kareler saniyede bir gönderiliyor gibi ilerliyor, böylece telefon
/// kontrolünün 3 sn aralığı ve kare hız sınırı (250 ms) gerçek kurallarla çalışıyor, test beklemiyor.
/// </para>
/// </remarks>
public class MonitoringToDecisionE2ETests(PostgresFixture fx) : IClassFixture<PostgresFixture>
{
    private readonly FakeTimeProvider _clock = new(DateTimeOffset.UtcNow);
    private readonly ScriptedVision _scripted = new();
    private TestApi? _api;

    private TestApi Api => _api ??= new TestApi(fx, services: s =>
    {
        s.AddSingleton<TimeProvider>(_clock);
        s.AddSingleton<IFaceService>(new FakeFaceService());
        s.AddSingleton<IEvidenceStore>(new MemoryEvidenceStore());
        s.AddSingleton<IFrameAnalysisService>(_scripted);
        s.AddSingleton<IAudioAnalysisService>(_scripted);
    });

    private static MultipartFormDataContent Form(string field, byte[] data, string fileName, string contentType)
    {
        var file = new ByteArrayContent(data);
        file.Headers.ContentType = new MediaTypeHeaderValue(contentType);
        return new MultipartFormDataContent { { file, field, fileName } };
    }

    [SkippableFact]
    public async Task Events_during_exam_reach_the_reviewer_and_end_in_a_decision()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");

        var adminUser = TestData.UserWithRole(UserRole.Admin);
        var reviewerUser = TestData.UserWithRole(UserRole.Reviewer);
        await using (var db = fx.CreateContext())
        {
            db.Users.AddRange(adminUser, reviewerUser);
            await db.SaveChangesAsync();
        }

        var flow = new E2EFlow(Api);
        var reviewer = Api.As(reviewerUser);

        // 1–9. E5a akışı; değerlendirici sınava atanmış. Oturum InProgress.
        var exam = await flow.StartExamAsync(adminUser, reviewerUser.Id);
        var candidate = exam.Candidate;
        var t = 0;

        // Saniyede bir kare ve ses parçası (S4). Ses de gönderiliyor: kareler gelip ses gelmezse 10 sn sonra
        // ses boşluğu (MONITORING_GAP, S-24) açılırdı.
        async Task SecondsAsync(int count)
        {
            for (var i = 0; i < count; i++)
            {
                _clock.Advance(TimeSpan.FromSeconds(1));
                t++;
                await Step($"kare (t={t} sn)", HttpStatusCode.Accepted,
                    candidate.PostAsync($"{exam.SessionUrl}/frames", Form("frame", SessionMediaServiceTests.Jpeg, "kare.jpg", "image/jpeg")));
                await Step($"ses (t={t} sn)", HttpStatusCode.Accepted,
                    candidate.PostAsync($"{exam.SessionUrl}/audio", Form("audio", SessionMediaServiceTests.WebM, "ses.webm", "audio/webm")));
            }
        }

        // 10. Temiz başlangıç: yüz var, telefon yok, sessiz. İlk karede kimlik kontrolü de yapılıyor (eşleşiyor).
        await SecondsAsync(3);
        Assert.True(_scripted.IdentityChecks >= 1);

        // 11. Telefon (D4): 3 sn'de bir kontrol; üç kontrolde görünüyor, sonraki kontrolde kaybolunca bölüm kapanıyor.
        _scripted.PhoneVisible = true;
        await SecondsAsync(7);
        _scripted.PhoneVisible = false;
        await SecondsAsync(3);

        // 12. Konuşma (D5): art arda 3 parçada konuşma, ardından sessizlik bölümü kapatıyor.
        _scripted.Speaking = true;
        await SecondsAsync(3);
        _scripted.Speaking = false;
        await SecondsAsync(1);

        // 13. Sekme değiştirme (S4): tarayıcı olayı. Yanıtta skor yok (aday görmemeli).
        var tabBlur = await Step("sekme değiştirme", HttpStatusCode.Created,
            candidate.PostAsJsonAsync($"{exam.SessionUrl}/events", new { type = "TAB_BLUR", durationSec = 4 }));
        Assert.DoesNotContain("score", (await tabBlur.Content.ReadAsStringAsync()).ToLowerInvariant());

        // 14. Sanal makine (Y3): ajan imzalı sinyalde göstergeyi bildiriyor.
        await Step("ajan: sanal makine", HttpStatusCode.Accepted,
            flow.AgentSignalAsync(exam.SessionId, exam.AgentKey, new AgentIndicator("VM_DETECTED", "VirtualBox", "wmi:model")));

        await SecondsAsync(2);

        // Aday inceleme uçlarını açamaz: kendi skorunu ve olaylarını görmez (K-20).
        await Step("aday inceleme reddi", HttpStatusCode.Forbidden, candidate.GetAsync($"/api/review/sessions/{exam.SessionId}"));

        // 15. Teslim (E4).
        await Step("teslim", HttpStatusCode.NoContent, candidate.PostAsync($"{exam.SessionUrl}/submit", null));

        // 16. İnceleme paneli (A4, S5): oturum karar bekleyenlerde, riskli ve en güçlü gerekçe dolu.
        var list = await Body<ReviewSessionList>(await Step("inceleme listesi", HttpStatusCode.OK,
            reviewer.GetAsync($"/api/review/exams/{exam.ExamId}/sessions")));
        var row = Assert.Single(list.Sessions);
        Assert.Equal(exam.SessionId, row.SessionId);
        Assert.Equal(ReviewStatus.AwaitingReview, row.Status);
        Assert.Contains(SessionFlags.Risky, row.Flags);
        Assert.NotNull(row.TopReason);
        Assert.Equal(1, list.PendingCount);

        // 17. Oturum detayı: dört kaynaktan gelen olaylar zaman çizelgesinde, kanıt karesi telefonda.
        var detail = await Body<ReviewSessionDetail>(await Step("oturum detayı", HttpStatusCode.OK,
            reviewer.GetAsync($"/api/review/sessions/{exam.SessionId}")));
        var byType = detail.Events.ToLookup(e => e.Type);
        var phone = Assert.Single(byType[EventType.PHONE]);
        Assert.Equal(EventSource.Camera, phone.Source);
        Assert.InRange(phone.DurationSec, 5, 7); // t=4 ile t=10 arası (kapanış bir sonraki kontrolde)
        Assert.NotNull(phone.EvidenceUrl);
        Assert.Equal(EventSource.Audio, Assert.Single(byType[EventType.SPEECH]).Source);
        Assert.Equal(EventSource.Browser, Assert.Single(byType[EventType.TAB_BLUR]).Source);
        Assert.Single(byType[EventType.VM_DETECTED]);
        // Sahte servis her zaman cevap verdi ve kimlik eşleşti: boşluk ya da kimlik olayı olmamalı.
        Assert.Empty(byType[EventType.MONITORING_GAP]);
        Assert.Empty(byType[EventType.IDENTITY_MISMATCH]);
        Assert.Equal(row.RiskScore, detail.RiskScore);
        Assert.All(detail.Events, e => Assert.True(e.Contribution > 0, $"{e.Type} skora katkı yapmadı"));
        Assert.NotEmpty(detail.ScoreHistory);

        // 18. Yanlış alarm (S5): değerlendirici sekme olayını işaretler; olay silinmez, skordan çıkar.
        var tab = Assert.Single(byType[EventType.TAB_BLUR]);
        await Step("yanlış alarm", HttpStatusCode.NoContent, reviewer.PostAsync($"/api/events/{tab.Id}/false-alarm", null));
        var afterFalseAlarm = await Body<ReviewSessionDetail>(await Step("detay (yanlış alarmdan sonra)", HttpStatusCode.OK,
            reviewer.GetAsync($"/api/review/sessions/{exam.SessionId}")));
        var marked = afterFalseAlarm.Events.Single(e => e.Id == tab.Id);
        Assert.True(marked.IsFalseAlarm);
        Assert.Equal(0, marked.Contribution);
        Assert.True(afterFalseAlarm.RiskScore < detail.RiskScore);

        // 19. Karar (A4): bir kez verilir; ikinci karar 409. Yönetici karar veremez (yalnızca atanmış değerlendirici).
        await Step("yönetici karar reddi", HttpStatusCode.Forbidden, exam.Admin.PostAsJsonAsync(
            $"/api/review/sessions/{exam.SessionId}/decision", new { decision = "Clean" }));
        await Step("karar", HttpStatusCode.NoContent, reviewer.PostAsJsonAsync($"/api/review/sessions/{exam.SessionId}/decision",
            new { decision = "Violation", note = "Telefon ve sanal makine birlikte; aday açıklama yapmadı." }));
        await Step("ikinci karar reddi", HttpStatusCode.Conflict, reviewer.PostAsJsonAsync(
            $"/api/review/sessions/{exam.SessionId}/decision", new { decision = "Clean" }));
        await Step("karardan sonra yanlış alarm reddi", HttpStatusCode.Conflict,
            reviewer.PostAsync($"/api/events/{phone.Id}/false-alarm", null));

        var decided = await Body<ReviewSessionDetail>(await Step("detay (karardan sonra)", HttpStatusCode.OK,
            reviewer.GetAsync($"/api/review/sessions/{exam.SessionId}")));
        Assert.Equal(ReviewStatus.Decided, decided.Status);
        Assert.Equal(SessionState.Decided, decided.State);
        Assert.Equal(ReviewDecisionType.Violation, decided.Decision!.Decision);

        // 20. Aday raporu (A4, E6): yönetici kararı ve olay özetini görüyor; PDF de üretiliyor (A5).
        var report = await Step("aday raporu", HttpStatusCode.OK, exam.Admin.GetAsync($"/api/reports/exams/{exam.ExamId}/sessions/{exam.SessionId}"));
        var reportJson = await report.Content.ReadAsStringAsync();
        Assert.Contains("\"Violation\"", reportJson);
        Assert.Contains("\"PHONE\"", reportJson);
        var pdf = await Step("rapor PDF", HttpStatusCode.OK,
            exam.Admin.GetAsync($"/api/reports/exams/{exam.ExamId}/sessions/{exam.SessionId}?format=Pdf"));
        Assert.Equal("application/pdf", pdf.Content.Headers.ContentType?.MediaType);

        // Sonuç: veritabanında karar ve denetim izi; kare ve ses diske yazılmadı, yalnızca telefonun kanıt karesi.
        await using var check = fx.CreateContext();
        var stored = await check.ExamSessions.AsNoTracking().Include(s => s.ReviewerDecision).SingleAsync(s => s.Id == exam.SessionId);
        Assert.Equal(SessionState.Decided, stored.State);
        Assert.Equal(reviewerUser.Id, stored.ReviewerDecision!.ReviewerId);
        Assert.True(await check.AuditLogs.AnyAsync(a => a.TargetId == exam.SessionId && a.Action == "review.decision"));
        Assert.True(await check.AuditLogs.AnyAsync(a => a.TargetId == exam.SessionId && a.Action == "review.view"));
        Assert.Equal(1, await check.EvidenceFrames.CountAsync(f => f.Event.ExamSessionId == exam.SessionId));
    }

    /// <summary>
    /// Görüntü servisinin yerine: testin ayarladığı duruma göre ölçüm döndürüyor. Kurallar (kaç ölçümde olay olur,
    /// ne zaman kapanır) API'de; burada yalnızca "karede ne var" bilgisi.
    /// </summary>
    private sealed class ScriptedVision : IFrameAnalysisService, IAudioAnalysisService
    {
        public volatile bool PhoneVisible;
        public volatile bool Speaking;
        private int _identityChecks;

        public int IdentityChecks => _identityChecks;

        public Task<FrameAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] frame, DateTimeOffset ts, bool phone, float[]? referenceVector, CancellationToken ct = default)
        {
            if (referenceVector is not null)
            {
                Interlocked.Increment(ref _identityChecks);
            }

            var phoneSeen = phone && PhoneVisible;
            return Task.FromResult(FrameAnalysisResult.Ok(new FrameMeasurement(
                FaceCount: 1, Yaw: 2, Pitch: -3, GazeAway: false,
                Phone: phone ? new PhoneReading(PhoneVisible, PhoneVisible ? 0.88 : 0.05) : null,
                Identity: referenceVector is null ? null : new IdentityReading(true, 0.91),
                EvidenceFrame: phoneSeen ? frame : null)));
        }

        public Task<AudioAnalysisResult> AnalyzeAsync(Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset ts, CancellationToken ct = default) =>
            Task.FromResult(AudioAnalysisResult.Ok(Speaking
                ? new AudioMeasurement(true, 0.93, 0.9, 1.0)
                : new AudioMeasurement(false, 0.04, 0, 1.0)));
    }
}
