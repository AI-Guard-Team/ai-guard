using System.Net;
using System.Net.Http.Headers;
using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using AIGuard.IntegrationTests.Sessions;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using static AIGuard.IntegrationTests.Events.EventTestHelpers;

namespace AIGuard.IntegrationTests.Monitoring;

/// <summary>
/// Şifreleme anahtarı ve görüntü servisi anahtarı olmayan ortam (yerel geliştirme, K-26). İzleme uçları ve teslim 500
/// vermemeli; servis anahtarı olmadığı için açılan MONITORING_GAP teslimde kanıt deposuna dokunmadan yazılmalı.
/// </summary>
public class MonitoringWithoutKeysTests(PostgresFixture fx) : IClassFixture<PostgresFixture>
{
    private TestApi? _api;

    private TestApi Api => _api ??= new TestApi(fx, services: s =>
    {
        // Anahtar yokmuş gibi: kayıtlı factory (AesGcmFieldEncryptor.FromConfiguration) anahtarsız bu istisnayı veriyor;
        // kanıt deposu da şifreleyiciye bağlı olduğu için çözümlenemiyor.
        s.AddSingleton<IFieldEncryptor>(_ => throw new InvalidOperationException("EVIDENCE_ENCRYPTION_KEY tanımlı değil."));
        // Servis anahtarı yokmuş gibi (CI'da VISION_SERVICE_KEY tanımlı olabilir; sonuç sabit olsun).
        s.AddSingleton<IFrameAnalysisService>(new NotConfiguredVision());
    });

    private async Task<ExamSession> SessionAsync()
    {
        await using var db = fx.CreateContext();
        var session = await InProgressSessionAsync(db);
        // Testler gerçek saatle çalışıyor; sınav şu an sürüyor olmalı.
        session.StartedAt = DateTimeOffset.UtcNow.AddMinutes(-1);
        session.EndsAt = DateTimeOffset.UtcNow.AddMinutes(30);
        await db.SaveChangesAsync();
        return session;
    }

    private static MultipartFormDataContent Form(string field, byte[] data, string fileName, string contentType)
    {
        var file = new ByteArrayContent(data);
        file.Headers.ContentType = new MediaTypeHeaderValue(contentType);
        return new MultipartFormDataContent { { file, field, fileName } };
    }

    private async Task<List<Event>> EventsAsync(Guid sessionId)
    {
        await using var db = fx.CreateContext();
        return await db.Events.AsNoTracking().Include(e => e.EvidenceFrame).Where(e => e.ExamSessionId == sessionId).ToListAsync();
    }

    [SkippableFact]
    public async Task Frames_and_submit_work_and_the_camera_gap_is_written()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var session = await SessionAsync();
        var client = Api.As(session.Candidate);

        var frame = await client.PostAsync($"/api/sessions/{session.Id}/frames",
            Form("frame", SessionMediaServiceTests.Jpeg, "kare.jpg", "image/jpeg"));
        Assert.Equal(HttpStatusCode.Accepted, frame.StatusCode);

        var submit = await client.PostAsync($"/api/sessions/{session.Id}/submit", null);
        Assert.Equal(HttpStatusCode.NoContent, submit.StatusCode);

        var gap = Assert.Single(await EventsAsync(session.Id));
        Assert.Equal(EventType.MONITORING_GAP, gap.Type);
        Assert.Null(gap.EvidenceFrame);
        var payload = JsonDocument.Parse(gap.Payload!).RootElement;
        Assert.Equal("camera", payload.GetProperty("component").GetString());
        Assert.Equal("NOT_CONFIGURED", payload.GetProperty("code").GetString());
        Assert.Equal("sessionEnd", payload.GetProperty("closedBy").GetString());

        await using var db = fx.CreateContext();
        var row = await db.ExamSessions.AsNoTracking().SingleAsync(s => s.Id == session.Id);
        Assert.Equal(SessionState.Completed, row.State);
        Assert.True(row.Flags.HasFlag(SessionFlags.MonitoringGap));
    }

    /// <summary>Servis anahtarı tanımlı olmayan istemcinin sonucu (VisionFrameAnalysisService, K-45).</summary>
    private sealed class NotConfiguredVision : IFrameAnalysisService
    {
        public Task<FrameAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] frame, DateTimeOffset ts, bool phone, float[]? referenceVector, CancellationToken ct = default) =>
            Task.FromResult(FrameAnalysisResult.Unavailable(null, "NOT_CONFIGURED"));
    }
}
