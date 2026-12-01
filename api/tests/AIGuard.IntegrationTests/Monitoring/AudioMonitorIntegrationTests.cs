using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Monitoring;
using AIGuard.Application.Sessions;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using AIGuard.Infrastructure.Persistence;
using AIGuard.IntegrationTests.Biometrics;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Time.Testing;
using static AIGuard.IntegrationTests.Events.EventTestHelpers;
using MsOptions = Microsoft.Extensions.Options.Options;

namespace AIGuard.IntegrationTests.Monitoring;

/// <summary>
/// Ses bölümlerinin veritabanına yazılması (D5, K-52): SPEECH olayı (kaynak, süre, güven, skor), teslimde ve otomatik
/// teslimde açık SPEECH bölümü ve S-24 boşluğunun oturum kapanmadan yazılması.
/// </summary>
public class AudioMonitorIntegrationTests(PostgresFixture fx) : IClassFixture<PostgresFixture>, IDisposable
{
    private static readonly byte[] WebM = [0x1A, 0x45, 0xDF, 0xA3];

    private readonly FakeTimeProvider _clock = Clock(); // EventTestHelpers.Now
    private readonly MemoryEvidenceStore _evidence = new();
    private readonly CameraMonitorStore _store = new();
    private readonly CameraMonitorOptions _options = new();
    private readonly List<ServiceProvider> _providers = [];

    private CameraMonitorStorage Storage(AppDbContext db) =>
        new(db, Service(db, _clock), _evidence, BiometricTestHelpers.Encryptor, _clock);

    private CameraEpisodeCloser Closer(AppDbContext db)
    {
        var provider = new ServiceCollection()
            .AddScoped(_ => fx.CreateContext())
            .AddScoped<ICameraMonitorStorage>(sp => Storage(sp.GetRequiredService<AppDbContext>()))
            .BuildServiceProvider();
        _providers.Add(provider);
        return new(_store, () => Storage(db), provider.GetRequiredService<IServiceScopeFactory>(),
            MsOptions.Create(_options), _clock, NullLogger<CameraEpisodeCloser>.Instance);
    }

    private CameraMonitor Monitor(AppDbContext db, IAudioAnalysisService audio) =>
        new(_store, new OneFaceVision(), audio, () => Storage(db), () => true, MsOptions.Create(_options), NullLogger<CameraMonitor>.Instance);

    public void Dispose()
    {
        foreach (var provider in _providers)
        {
            provider.Dispose();
        }

        GC.SuppressFinalize(this);
    }

    private async Task<ExamSession> SessionAsync()
    {
        await using var db = fx.CreateContext();
        return await InProgressSessionAsync(db);
    }

    private async Task<List<Event>> EventsAsync(Guid sessionId)
    {
        await using var db = fx.CreateContext();
        return await db.Events.AsNoTracking().Include(e => e.EvidenceFrame).Where(e => e.ExamSessionId == sessionId).ToListAsync();
    }

    private async Task<ExamSession> ReloadAsync(Guid sessionId)
    {
        await using var db = fx.CreateContext();
        return await db.ExamSessions.AsNoTracking().SingleAsync(s => s.Id == sessionId);
    }

    private static JsonElement Payload(Event e) => JsonDocument.Parse(e.Payload!).RootElement;

    /// <summary>Verilen alınma anlarında konuşma parçaları (her biri 1 sn, prob 0,9).</summary>
    private async Task SpeakAsync(Guid sessionId, params double[] seconds)
    {
        await using var db = fx.CreateContext();
        var monitor = Monitor(db, new ScriptedAudio(seconds.Select(_ => true)));
        foreach (var s in seconds)
        {
            await monitor.AnalyzeAudioAsync(sessionId, WebM, AudioFormat.WebM, Now.AddSeconds(s));
        }
    }

    [SkippableFact]
    public async Task Speech_episode_is_written_as_one_audio_event_and_scored()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var session = await SessionAsync();

        await using (var db = fx.CreateContext())
        {
            // S S S sessizlik: bölüm sessizlikte, istek içinde yazılıyor.
            var monitor = Monitor(db, new ScriptedAudio([true, true, true, false]));
            for (var s = -4; s <= -1; s++)
            {
                await monitor.AnalyzeAudioAsync(session.Id, WebM, AudioFormat.WebM, Now.AddSeconds(s));
            }
        }

        var e = Assert.Single(await EventsAsync(session.Id));
        Assert.Equal(EventType.SPEECH, e.Type);
        Assert.Equal(EventSource.Audio, e.Source); // EventCatalog (K-16)
        Assert.Equal(Now.AddSeconds(-5), e.StartedAt); // ilk parçanın başı
        Assert.Equal(3, e.DurationSec);
        Assert.Equal(0.9, e.Confidence);
        Assert.Null(e.EvidenceFrame);
        Assert.Empty(_evidence.Files);
        var p = Payload(e);
        Assert.Equal(3, p.GetProperty("chunks").GetInt32());
        Assert.Equal(2.1, p.GetProperty("speechSec").GetDouble(), 6);
        Assert.Equal("condition", p.GetProperty("closedBy").GetString());

        Assert.True((await ReloadAsync(session.Id)).RiskScore > 0); // skora girdi
    }

    [SkippableFact]
    public async Task Submitting_writes_the_open_speech_episode_before_the_session_closes()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var session = await SessionAsync();
        await SpeakAsync(session.Id, -2, -1);
        Assert.Empty(await EventsAsync(session.Id)); // konuşma sürüyor

        await using (var db = fx.CreateContext())
        {
            var result = await new SessionService(db, Service(db, _clock), _clock, monitoring: Closer(db)).SubmitAsync(session.Id);
            Assert.Equal(SessionOperationStatus.Success, result.Status);
        }

        var e = Assert.Single(await EventsAsync(session.Id));
        Assert.Equal(EventType.SPEECH, e.Type);
        Assert.Equal(Now.AddSeconds(-3), e.StartedAt);
        Assert.Equal(2, e.DurationSec);
        Assert.Equal("sessionEnd", Payload(e).GetProperty("closedBy").GetString());

        Assert.True(_store.TryGet(session.Id, out var state));
        Assert.True(state.Closed);
        Assert.Equal(SessionState.Completed, (await ReloadAsync(session.Id)).State);
    }

    [SkippableFact]
    public async Task Automatic_submission_writes_the_open_no_audio_gap()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var session = await SessionAsync();

        // S-24: kareler 12 sn geliyor, ses hiç gelmiyor.
        await using (var db = fx.CreateContext())
        {
            var monitor = Monitor(db, new ScriptedAudio([]));
            for (var s = -12; s <= 0; s++)
            {
                await monitor.AnalyzeFrameAsync(session.Id, [0xFF, 0xD8, 0xFF], Now.AddSeconds(s));
            }
        }

        Assert.Empty(await EventsAsync(session.Id));

        _clock.Advance(TimeSpan.FromMinutes(31));
        await using (var db = fx.CreateContext())
        {
            await new SessionTimekeeper(db, Service(db, _clock), _clock, monitoring: Closer(db)).RunOnceAsync();
        }

        var gap = Assert.Single(await EventsAsync(session.Id));
        Assert.Equal(EventType.MONITORING_GAP, gap.Type);
        Assert.Equal(EventSource.System, gap.Source);
        Assert.Equal(Now.AddSeconds(-12), gap.StartedAt);
        Assert.Equal(12, gap.DurationSec); // son kareye kadar
        var p = Payload(gap);
        Assert.Equal("audio", p.GetProperty("component").GetString());
        Assert.Equal("NO_AUDIO", p.GetProperty("code").GetString());
        Assert.Equal("sessionEnd", p.GetProperty("closedBy").GetString());

        var row = await ReloadAsync(session.Id);
        Assert.Equal(SessionState.Completed, row.State);
        Assert.True(row.Flags.HasFlag(SessionFlags.MonitoringGap));
    }

    [SkippableFact]
    public async Task Without_keys_audio_and_submit_work_and_the_audio_gap_is_written_separately()
    {
        // Şifreleme ve servis anahtarı olmayan yerel ortam: ses ucu ve teslim 500 vermiyor, kamera ve ses boşlukları
        // ayrı ayrı (component) ve kanıt deposuna dokunmadan yazılıyor (K-26, K-52).
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var api = new TestApi(fx, services: s =>
        {
            s.AddSingleton<IFieldEncryptor>(_ => throw new InvalidOperationException("EVIDENCE_ENCRYPTION_KEY tanımlı değil."));
            s.AddSingleton<IFrameAnalysisService>(new NotConfiguredVision());
            s.AddSingleton<IAudioAnalysisService>(new NotConfiguredAudio());
        });

        ExamSession session;
        await using (var db = fx.CreateContext())
        {
            session = await InProgressSessionAsync(db);
            // HTTP testi gerçek saatle çalışıyor; sınav şu an sürüyor olmalı.
            session.StartedAt = DateTimeOffset.UtcNow.AddMinutes(-1);
            session.EndsAt = DateTimeOffset.UtcNow.AddMinutes(30);
            await db.SaveChangesAsync();
        }

        var client = api.As(session.Candidate);
        var frame = await client.PostAsync($"/api/sessions/{session.Id}/frames",
            Form("frame", Sessions.SessionMediaServiceTests.Jpeg, "kare.jpg", "image/jpeg"));
        var audio = await client.PostAsync($"/api/sessions/{session.Id}/audio",
            Form("audio", Sessions.SessionMediaServiceTests.WebM, "ses.webm", "audio/webm"));
        Assert.Equal(System.Net.HttpStatusCode.Accepted, frame.StatusCode);
        Assert.Equal(System.Net.HttpStatusCode.Accepted, audio.StatusCode);

        var submit = await client.PostAsync($"/api/sessions/{session.Id}/submit", null);
        Assert.Equal(System.Net.HttpStatusCode.NoContent, submit.StatusCode);

        var gaps = await EventsAsync(session.Id);
        Assert.Equal(2, gaps.Count);
        Assert.All(gaps, g =>
        {
            Assert.Equal(EventType.MONITORING_GAP, g.Type);
            Assert.Null(g.EvidenceFrame);
            Assert.Equal("NOT_CONFIGURED", Payload(g).GetProperty("code").GetString());
            Assert.Equal("sessionEnd", Payload(g).GetProperty("closedBy").GetString());
        });
        Assert.Equal(["audio", "camera"], gaps.Select(g => Payload(g).GetProperty("component").GetString()).Order());
        Assert.Equal(SessionState.Completed, (await ReloadAsync(session.Id)).State);
    }

    private static MultipartFormDataContent Form(string field, byte[] data, string fileName, string contentType)
    {
        var file = new ByteArrayContent(data);
        file.Headers.ContentType = new System.Net.Http.Headers.MediaTypeHeaderValue(contentType);
        return new MultipartFormDataContent { { file, field, fileName } };
    }

    /// <summary>Servis anahtarı tanımlı olmayan istemcilerin sonucu (Vision*AnalysisService).</summary>
    private sealed class NotConfiguredVision : IFrameAnalysisService
    {
        public Task<FrameAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] frame, DateTimeOffset ts, bool phone, float[]? referenceVector, CancellationToken ct = default) =>
            Task.FromResult(FrameAnalysisResult.Unavailable(null, "NOT_CONFIGURED"));
    }

    private sealed class NotConfiguredAudio : IAudioAnalysisService
    {
        public Task<AudioAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset ts, CancellationToken ct = default) =>
            Task.FromResult(AudioAnalysisResult.Unavailable(null, "NOT_CONFIGURED"));
    }

    /// <summary>Sırayla konuşma (true) ya da sessizlik (false) dönen ses servisi; sonra sessizlik.</summary>
    private sealed class ScriptedAudio(IEnumerable<bool> speech) : IAudioAnalysisService
    {
        private readonly Queue<bool> _steps = new(speech);

        public Task<AudioAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset ts, CancellationToken ct = default)
        {
            var speech = _steps.TryDequeue(out var s) && s;
            return Task.FromResult(AudioAnalysisResult.Ok(speech
                ? new AudioMeasurement(true, 0.9, 0.7, 1)
                : new AudioMeasurement(false, 0.02, 0, 1)));
        }
    }

    /// <summary>Temiz kare: tek yüz, bakış yok; istenen telefon ve kimlik sonuçları sözleşmeye uygun.</summary>
    private sealed class OneFaceVision : IFrameAnalysisService
    {
        public Task<FrameAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] frame, DateTimeOffset ts, bool phone, float[]? referenceVector, CancellationToken ct = default) =>
            Task.FromResult(FrameAnalysisResult.Ok(new FrameMeasurement(
                1, 1, 1, false,
                phone ? new PhoneReading(false, 0.1) : null,
                referenceVector is not null ? new IdentityReading(true, 0.7) : null,
                null)));
    }
}
