using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Monitoring;
using AIGuard.Domain.Enums;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Time.Testing;
using MsOptions = Microsoft.Extensions.Options.Options;

namespace AIGuard.UnitTests.Monitoring;

/// <summary>
/// Ses parçasının CameraMonitor'daki akışı (D5, K-52): SPEECH, INVALID_AUDIO, ses kaynaklı MONITORING_GAP, S-24,
/// oturum bitişi, temizlik turu, paralel ses ve kare istekleri. Görüntü servisi ve veritabanı sahte; saat her
/// parçanın alınma anı ve temizlik için FakeTimeProvider.
/// </summary>
public class AudioMonitorTests
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 1, 10, 0, 0, TimeSpan.Zero);
    private static readonly Guid Session = Guid.NewGuid();
    private static readonly byte[] WebM = [0x1A, 0x45, 0xDF, 0xA3];

    private readonly CameraMonitorOptions _options = new();
    private readonly CameraMonitorStore _store = new();
    private readonly FakeAudio _audio = new();
    private readonly FakeVision _vision = new();
    private readonly FakeStorage _storage = new();
    private readonly FakeTimeProvider _clock = new(T0);

    private int _storageResolutions;

    private CameraMonitor Monitor() =>
        new(_store, _vision, _audio, () => { _storageResolutions++; return _storage; }, () => true,
            MsOptions.Create(_options), NullLogger<CameraMonitor>.Instance);

    private ServiceProvider? _services;

    private CameraEpisodeCloser Closer() =>
        new(_store, () => _storage,
            (_services ??= new ServiceCollection().AddScoped<ICameraMonitorStorage>(_ => _storage).BuildServiceProvider())
                .GetRequiredService<IServiceScopeFactory>(),
            MsOptions.Create(_options), _clock, NullLogger<CameraEpisodeCloser>.Instance);

    private Task Chunk(double second) => Monitor().AnalyzeAudioAsync(Session, WebM, AudioFormat.WebM, T0.AddSeconds(second));

    private Task Frame(double second) => Monitor().AnalyzeFrameAsync(Session, [0xFF, 0xD8, 0xFF], T0.AddSeconds(second));

    /// <summary>Saniyede bir kare ve ses, tarayıcıdaki gibi.</summary>
    private async Task Both(int from, int to)
    {
        for (var s = from; s <= to; s++)
        {
            await Frame(s);
            await Chunk(s + 0.5);
        }
    }

    private List<CameraEpisode> Recorded(EventType? type = null) =>
        _storage.Recorded.Where(e => type is null || e.Type == type).ToList();

    private static JsonElement Payload(CameraEpisode e) => JsonDocument.Parse(e.Payload).RootElement;

    private static AudioAnalysisResult Speech(double prob = 0.9) => AudioAnalysisResult.Ok(new AudioMeasurement(true, prob, 0.7, 1));

    private static AudioAnalysisResult Silence() => AudioAnalysisResult.Ok(new AudioMeasurement(false, 0.02, 0, 1));

    // ---------- SPEECH ----------

    [Fact]
    public async Task One_speech_chunk_is_not_an_event()
    {
        _audio.Script(Speech(), Silence(), Silence());

        await Chunk(1);
        await Chunk(2);
        await Chunk(3);
        await Closer().CloseSessionAsync(Session);

        Assert.Empty(_storage.Recorded);
        Assert.Equal(3, _audio.Calls.Count);
    }

    [Fact]
    public async Task Two_speech_chunks_write_one_speech_event_when_speech_ends()
    {
        _audio.Script(Speech(0.7), Speech(0.92), Speech(0.8));
        await Chunk(1);
        await Chunk(2);
        await Chunk(3);
        Assert.Empty(Recorded()); // bölüm sürüyor; bitince tek kayıt

        _audio.Respond = Silence;
        await Chunk(4);

        var speech = Assert.Single(Recorded());
        Assert.Equal(EventType.SPEECH, speech.Type);
        Assert.Equal(T0, speech.StartedAt);    // ilk parçanın başı (1 − 1 sn)
        Assert.Equal(3, speech.DurationSec);   // son konuşma parçasının alınma anına
        Assert.Equal(0.92, speech.Confidence); // en yüksek prob
        Assert.Null(speech.Evidence);          // ses saklanmıyor
        Assert.Equal(3, Payload(speech).GetProperty("chunks").GetInt32());
        Assert.Equal(EpisodeEnd.Condition, Payload(speech).GetProperty("closedBy").GetString());
    }

    [Fact]
    public async Task Request_follows_the_chunk_format_and_receipt_time()
    {
        await Monitor().AnalyzeAudioAsync(Session, [1, 2], AudioFormat.Wav, T0.AddSeconds(7));

        var call = Assert.Single(_audio.Calls);
        Assert.Equal((Session, AudioFormat.Wav, T0.AddSeconds(7)), (call.SessionId, call.Format, call.Ts));
    }

    [Fact]
    public async Task Invalid_audio_neither_breaks_nor_extends_the_speech_run_and_is_not_a_gap()
    {
        // S (geçersiz) S sessizlik: geçersiz parça atlandı, iki konuşma parçası art arda sayıldı.
        _audio.Script(Speech(), AudioAnalysisResult.InvalidAudio(), Speech(), Silence());

        for (var s = 1; s <= 4; s++)
        {
            await Chunk(s);
        }

        var speech = Assert.Single(Recorded());
        Assert.Equal(EventType.SPEECH, speech.Type);
        Assert.Equal(2, Payload(speech).GetProperty("chunks").GetInt32());
        Assert.Equal(3, speech.DurationSec); // 0–3. sn; geçersiz parça bölümü kesmedi
        Assert.Empty(Recorded(EventType.MONITORING_GAP));
    }

    [Fact]
    public async Task Single_speech_chunks_separated_by_invalid_audio_are_still_one_run()
    {
        // Geçersiz parça bölümü sürdürmüyor da: S (geçersiz) sessizlik → tek konuşma parçası, olay yok.
        _audio.Script(Speech(), AudioAnalysisResult.InvalidAudio(), Silence());

        for (var s = 1; s <= 3; s++)
        {
            await Chunk(s);
        }

        Assert.Empty(_storage.Recorded);
    }

    // ---------- ses kaynaklı MONITORING_GAP ----------

    [Fact]
    public async Task Audio_service_outage_is_a_single_audio_gap_written_on_the_first_success()
    {
        _audio.Respond = () => AudioAnalysisResult.Unavailable(503, "MODELS_NOT_READY");
        for (var s = 0; s <= 3; s++)
        {
            await Chunk(s);
        }

        Assert.Empty(Recorded());

        _audio.Respond = Silence;
        await Chunk(4);
        await Chunk(5);

        var gap = Assert.Single(Recorded());
        Assert.Equal(EventType.MONITORING_GAP, gap.Type);
        Assert.Equal(T0, gap.StartedAt);
        Assert.Equal(4, gap.DurationSec);
        var p = Payload(gap);
        Assert.Equal("audio", p.GetProperty("component").GetString());
        Assert.Equal(4, p.GetProperty("failedChunks").GetInt32());
        Assert.Equal(503, p.GetProperty("status").GetInt32());
        Assert.Equal("MODELS_NOT_READY", p.GetProperty("code").GetString());
        Assert.Equal(EpisodeEnd.Recovered, p.GetProperty("closedBy").GetString());
    }

    [Fact]
    public async Task Service_error_does_not_break_the_speech_run()
    {
        // Kameradaki gibi: servis hatası bölüme dokunmuyor, yalnızca boşluk açıyor.
        _audio.Script(Speech(), AudioAnalysisResult.Unavailable(null, "TIMEOUT"), Speech(), Silence());

        for (var s = 1; s <= 4; s++)
        {
            await Chunk(s);
        }

        Assert.Equal(2, Payload(Assert.Single(Recorded(EventType.SPEECH))).GetProperty("chunks").GetInt32());
        Assert.Single(Recorded(EventType.MONITORING_GAP));
    }

    [Fact]
    public async Task Missing_service_key_opens_an_audio_gap_without_touching_storage()
    {
        // Anahtar yok: istemci NOT_CONFIGURED dönüyor. Depolama (şifreleyici) yalnızca yazarken çözümleniyor.
        _audio.Respond = () => AudioAnalysisResult.Unavailable(null, "NOT_CONFIGURED");
        await Chunk(0);
        await Chunk(1);
        Assert.Equal(0, _storageResolutions);

        await Closer().CloseSessionAsync(Session);

        var gap = Assert.Single(Recorded());
        Assert.Equal("NOT_CONFIGURED", Payload(gap).GetProperty("code").GetString());
        Assert.Equal(EpisodeEnd.SessionEnd, Payload(gap).GetProperty("closedBy").GetString());
    }

    [Fact]
    public async Task Camera_and_audio_gaps_are_separate_episodes()
    {
        // Vision tamamen çöktü, sonra düzeldi: kaynağa göre iki ayrı boşluk.
        _vision.Respond = () => FrameAnalysisResult.Unavailable(null, "UNREACHABLE");
        _audio.Respond = () => AudioAnalysisResult.Unavailable(null, "UNREACHABLE");
        await Both(0, 2);

        _vision.Respond = FakeVision.Clean;
        await Frame(3);
        Assert.Equal("camera", Payload(Assert.Single(Recorded())).GetProperty("component").GetString());

        _audio.Respond = Silence;
        await Chunk(3.5);

        var gaps = Recorded(EventType.MONITORING_GAP);
        Assert.Equal(["audio", "camera"], gaps.Select(g => Payload(g).GetProperty("component").GetString()).Order());
        var camera = gaps.Single(g => Payload(g).GetProperty("component").GetString() == "camera");
        var audio = gaps.Single(g => Payload(g).GetProperty("component").GetString() == "audio");
        Assert.Equal(3, Payload(camera).GetProperty("failedFrames").GetInt32());
        Assert.Equal(3, Payload(audio).GetProperty("failedChunks").GetInt32());
        Assert.Equal((T0, 3d), (camera.StartedAt, camera.DurationSec));
        Assert.Equal((T0.AddSeconds(0.5), 3d), (audio.StartedAt, audio.DurationSec));
    }

    // ---------- S-24: kareler geliyor, ses gelmiyor ----------

    [Fact]
    public async Task Frames_without_audio_open_a_gap_at_the_threshold_and_audio_closes_it()
    {
        for (var s = 0; s <= 9; s++)
        {
            await Frame(s);
        }

        await Frame(9.9);
        Assert.True(_store.TryGet(Session, out var state));
        Assert.False(state.AudioPresence.HasOpen); // 9,9 sn: henüz değil

        await Frame(10); // sınır değer
        Assert.True(state.AudioPresence.HasOpen);
        Assert.Empty(Recorded()); // bitince tek kayıt

        for (var s = 11; s <= 15; s++)
        {
            await Frame(s);
        }

        await Chunk(15.5);

        var gap = Assert.Single(Recorded());
        Assert.Equal(EventType.MONITORING_GAP, gap.Type);
        Assert.Equal(T0, gap.StartedAt);
        Assert.Equal(15.5, gap.DurationSec);
        var p = Payload(gap);
        Assert.Equal("audio", p.GetProperty("component").GetString());
        Assert.Equal(MonitoringGap.NoAudioCode, p.GetProperty("code").GetString());
        Assert.Equal(EpisodeEnd.Recovered, p.GetProperty("closedBy").GetString());
    }

    [Fact]
    public async Task Regular_audio_never_opens_the_no_audio_gap()
    {
        await Both(0, 30);
        await Closer().CloseSessionAsync(Session);

        Assert.Empty(_storage.Recorded);
    }

    [Fact]
    public async Task No_frames_means_no_audio_gap()
    {
        // Ses kesildi ama kare de gelmiyor: S-24 değil, CONNECTION_LOST'un işi.
        await Both(0, 3);

        _clock.SetUtcNow(T0.AddSeconds(60));
        await Closer().SweepAsync();
        await Closer().CloseSessionAsync(Session);

        Assert.Empty(_storage.Recorded);
    }

    [Fact]
    public async Task Pause_in_frames_restarts_the_count()
    {
        // İzin geri alındı: tarayıcı kare ve sesi birlikte durdurdu, oturum PermissionPending (kareler 409). 30 sn sonra
        // dönüşte yalnızca kareler geliyor; izinsiz süre ses boşluğuna eklenmiyor, sayaç dönüşten başlıyor.
        await Both(0, 5);
        for (var s = 36; s <= 45; s++)
        {
            await Frame(s);
        }

        Assert.True(_store.TryGet(Session, out var state));
        Assert.False(state.AudioPresence.HasOpen);

        await Frame(46);
        Assert.True(state.AudioPresence.HasOpen);
        Assert.Equal(T0.AddSeconds(36), state.AudioPresence.Gap!.StartedAt);
    }

    [Fact]
    public async Task Sweep_closes_the_no_audio_gap_at_the_last_frame_when_frames_stop()
    {
        for (var s = 0; s <= 12; s++)
        {
            await Frame(s);
        }

        _clock.SetUtcNow(T0.AddSeconds(21.9));
        await Closer().SweepAsync();
        Assert.Empty(Recorded());

        _clock.SetUtcNow(T0.AddSeconds(22));
        await Closer().SweepAsync();

        var gap = Assert.Single(Recorded());
        Assert.Equal(12, gap.DurationSec);
        Assert.Equal(EpisodeEnd.Stale, Payload(gap).GetProperty("closedBy").GetString());
    }

    // ---------- oturum bitişi ve temizlik ----------

    [Fact]
    public async Task Ending_the_session_writes_the_open_speech_episode_and_audio_gaps()
    {
        // Kareler 0–12 (ses yok → S-24 açık); sonra konuşma 13, 14; servis 15'te yanıt vermedi.
        for (var s = 0; s <= 12; s++)
        {
            await Frame(s);
        }

        _audio.Script(Speech(), Speech(), AudioAnalysisResult.Unavailable(503, "MODELS_NOT_READY"));
        await Chunk(13);
        await Chunk(14);
        await Chunk(15);
        Assert.Single(Recorded()); // S-24 ilk seste kapandı

        await Closer().CloseSessionAsync(Session);

        Assert.Equal(
            [EventType.SPEECH, EventType.MONITORING_GAP, EventType.MONITORING_GAP],
            Recorded().Select(e => e.Type).Order());
        var speech = Recorded(EventType.SPEECH).Single();
        Assert.Equal(T0.AddSeconds(12), speech.StartedAt);
        Assert.Equal(2, speech.DurationSec);
        Assert.Equal(EpisodeEnd.SessionEnd, Payload(speech).GetProperty("closedBy").GetString());
        Assert.Contains(Recorded(EventType.MONITORING_GAP), g => Payload(g).TryGetProperty("failedChunks", out _)
            && Payload(g).GetProperty("closedBy").GetString() == EpisodeEnd.SessionEnd);

        // Kapanıştan sonra gelen parça işlenmiyor.
        var calls = _audio.Calls.Count;
        await Chunk(16);
        Assert.Equal(calls, _audio.Calls.Count);
    }

    [Fact]
    public async Task Sweep_writes_an_open_speech_episode_when_audio_stops()
    {
        _audio.Respond = () => Speech();
        await Chunk(1);
        await Chunk(2);

        _clock.SetUtcNow(T0.AddSeconds(11.9));
        await Closer().SweepAsync();
        Assert.Empty(Recorded());

        _clock.SetUtcNow(T0.AddSeconds(12));
        await Closer().SweepAsync();

        var speech = Assert.Single(Recorded());
        Assert.Equal(EventType.SPEECH, speech.Type);
        Assert.Equal(EpisodeEnd.Stale, Payload(speech).GetProperty("closedBy").GetString());
    }

    [Fact]
    public async Task Sweep_closes_a_stale_audio_service_gap()
    {
        _audio.Respond = () => AudioAnalysisResult.Unavailable(null, "UNREACHABLE");
        await Chunk(0);
        await Chunk(1);

        _clock.SetUtcNow(T0.AddSeconds(11));
        await Closer().SweepAsync();

        var gap = Assert.Single(Recorded());
        Assert.Equal(1, gap.DurationSec);
        Assert.Equal(EpisodeEnd.Stale, Payload(gap).GetProperty("closedBy").GetString());
    }

    [Fact]
    public async Task Idle_state_with_audio_only_is_removed()
    {
        await Chunk(0);

        _clock.SetUtcNow(T0.AddSeconds(_options.IdleRemoveAfterSeconds));
        await Closer().SweepAsync();

        Assert.False(_store.TryGet(Session, out _));
    }

    [Fact]
    public async Task Audio_keeps_the_state_active()
    {
        // Yalnızca ses gelse de son etkinlik ilerliyor; durum boşta sayılıp silinmiyor.
        await Frame(0);
        await Chunk(100);

        _clock.SetUtcNow(T0.AddSeconds(_options.IdleRemoveAfterSeconds));
        await Closer().SweepAsync();

        Assert.True(_store.TryGet(Session, out _));
    }

    [Fact]
    public async Task Audio_result_arriving_after_the_session_closed_is_dropped()
    {
        _audio.Respond = () => Speech();
        await Chunk(0);

        var release = new TaskCompletionSource();
        _audio.Script(async () =>
        {
            await release.Task;
            return Speech();
        });
        var pending = Chunk(1);
        await _audio.WaitForCallsAsync(2);
        await Closer().CloseSessionAsync(Session); // tek parça: olay yok
        release.SetResult();
        await pending;
        await Closer().CloseSessionAsync(Session);

        Assert.Empty(_storage.Recorded);
    }

    // ---------- eşzamanlılık ----------

    [Fact]
    public async Task Frame_is_processed_while_an_audio_request_waits_for_vision()
    {
        // Kilit vision çağrısı sırasında tutulmuyor: ses yanıtı beklerken aynı oturumun karesi işleniyor.
        var release = new TaskCompletionSource();
        _audio.Script(async () =>
        {
            await release.Task;
            return Speech();
        });
        _audio.Respond = () => Speech();

        var audio = Chunk(1);
        await _audio.WaitForCallsAsync(1);

        _vision.Respond = () => FakeVision.Measure(faces: 2);
        await Frame(1.2).WaitAsync(TimeSpan.FromSeconds(5));
        _vision.Respond = FakeVision.Clean;
        await Frame(2.2).WaitAsync(TimeSpan.FromSeconds(5));
        Assert.Equal(EventType.MULTIPLE_FACES, Assert.Single(Recorded()).Type);

        release.SetResult();
        await audio;
        await Chunk(2);
        _audio.Respond = Silence;
        await Chunk(3);

        Assert.Equal(2, Payload(Assert.Single(Recorded(EventType.SPEECH))).GetProperty("chunks").GetInt32());
    }

    [Fact]
    public async Task Audio_is_processed_while_a_frame_request_waits_for_vision()
    {
        var release = new TaskCompletionSource();
        _vision.Script(async () =>
        {
            await release.Task;
            return FakeVision.Clean();
        });

        var frame = Frame(0);
        await _vision.WaitForCallsAsync(1);

        _audio.Script(Speech(), Speech(), Silence());
        await Chunk(0.5).WaitAsync(TimeSpan.FromSeconds(5));
        await Chunk(1.5).WaitAsync(TimeSpan.FromSeconds(5));
        await Chunk(2.5).WaitAsync(TimeSpan.FromSeconds(5));
        Assert.Equal(EventType.SPEECH, Assert.Single(Recorded()).Type);

        release.SetResult();
        await frame;
        Assert.Single(_vision.Calls);
    }

    [Fact]
    public async Task Parallel_audio_and_frames_from_many_threads_keep_the_state_consistent()
    {
        // Ses ve kare istekleri aynı oturum durumuna paralel geliyor; hepsi konuşma ve iki yüz. Sonunda tek SPEECH ve
        // tek MULTIPLE_FACES bölümü açık olmalı, kapanışta ikisi de bir kez yazılmalı.
        _audio.Respond = () => Speech();
        _vision.Respond = () => FakeVision.Measure(faces: 2);
        var monitor = Monitor();

        var tasks = Enumerable.Range(0, 200).Select(i => Task.Run(() => i % 2 == 0
            ? monitor.AnalyzeAudioAsync(Session, WebM, AudioFormat.WebM, T0.AddMilliseconds(i * 10))
            : monitor.AnalyzeFrameAsync(Session, [0xFF, 0xD8, 0xFF], T0.AddMilliseconds(i * 10))));
        await Task.WhenAll(tasks);

        Assert.Empty(Recorded());
        await Closer().CloseSessionAsync(Session);

        Assert.Equal([EventType.MULTIPLE_FACES, EventType.SPEECH], Recorded().Select(e => e.Type).Order());
        var speech = Recorded(EventType.SPEECH).Single();
        Assert.InRange(Payload(speech).GetProperty("chunks").GetInt32(), 2, 100); // ters sıradakiler yok sayılmış olabilir
    }

    [Fact]
    public async Task Late_result_of_an_earlier_chunk_is_ignored()
    {
        // 1. sn'nin parçası yolda kaldı, 2. sn'ninki önce geldi; geç gelen sessizlik seriyi kesmiyor.
        var release = new TaskCompletionSource();
        _audio.Script(async () =>
        {
            await release.Task;
            return Silence();
        });
        _audio.Respond = () => Speech();

        var late = Chunk(1);
        await _audio.WaitForCallsAsync(1);
        await Chunk(2);
        release.SetResult();
        await late;
        await Chunk(3);
        _audio.Respond = Silence;
        await Chunk(4);

        var speech = Assert.Single(Recorded(EventType.SPEECH));
        Assert.Equal(2, Payload(speech).GetProperty("chunks").GetInt32());
        Assert.Equal(T0.AddSeconds(1), speech.StartedAt);
    }

    // ---------- sahteler ----------

    private sealed class FakeAudio : IAudioAnalysisService
    {
        private readonly Queue<Func<Task<AudioAnalysisResult>>> _script = new();
        private readonly SemaphoreSlim _called = new(0);

        public List<(Guid SessionId, AudioFormat Format, DateTimeOffset Ts)> Calls { get; } = [];

        /// <summary>Senaryo bitince kullanılan yanıt: sessizlik.</summary>
        public Func<AudioAnalysisResult> Respond { get; set; } = Silence;

        public void Script(params AudioAnalysisResult[] steps)
        {
            foreach (var step in steps)
            {
                _script.Enqueue(() => Task.FromResult(step));
            }
        }

        public void Script(Func<Task<AudioAnalysisResult>> step) => _script.Enqueue(step);

        public async Task WaitForCallsAsync(int count)
        {
            while (true)
            {
                lock (Calls)
                {
                    if (Calls.Count >= count)
                    {
                        return;
                    }
                }

                await _called.WaitAsync(TimeSpan.FromSeconds(5));
            }
        }

        public Task<AudioAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset ts, CancellationToken ct = default)
        {
            Func<Task<AudioAnalysisResult>>? step;
            lock (Calls)
            {
                Calls.Add((sessionId, format, ts));
                _script.TryDequeue(out step);
            }

            _called.Release();
            return step is not null ? step() : Task.FromResult(Respond());
        }
    }

    private sealed class FakeVision : IFrameAnalysisService
    {
        private readonly Queue<Func<Task<FrameAnalysisResult>>> _script = new();
        private readonly SemaphoreSlim _called = new(0);

        public List<DateTimeOffset> Calls { get; } = [];

        public Func<FrameAnalysisResult> Respond { get; set; } = Clean;

        public static FrameAnalysisResult Clean() => Measure(faces: 1);

        public static FrameAnalysisResult Measure(int faces) =>
            FrameAnalysisResult.Ok(new FrameMeasurement(faces, 1, 0, false, null, null, null));

        public void Script(Func<Task<FrameAnalysisResult>> step) => _script.Enqueue(step);

        public async Task WaitForCallsAsync(int count)
        {
            while (true)
            {
                lock (Calls)
                {
                    if (Calls.Count >= count)
                    {
                        return;
                    }
                }

                await _called.WaitAsync(TimeSpan.FromSeconds(5));
            }
        }

        // Telefon ve kimlik istenmiş olsa da alanları boş: bu testler kare kurallarını değil akışı sınıyor.
        public Task<FrameAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] frame, DateTimeOffset ts, bool phone, float[]? referenceVector, CancellationToken ct = default)
        {
            Func<Task<FrameAnalysisResult>>? step;
            lock (Calls)
            {
                Calls.Add(ts);
                _script.TryDequeue(out step);
            }

            _called.Release();
            return step is not null ? step() : Task.FromResult(Respond());
        }
    }

    private sealed class FakeStorage : ICameraMonitorStorage
    {
        public List<CameraEpisode> Recorded { get; } = [];

        // Vektör yok: kimlik kontrolü bu oturumda kapanıyor, kare akışı sade kalıyor.
        public Task<float[]?> LoadReferenceVectorAsync(Guid sessionId, CancellationToken ct = default) => Task.FromResult<float[]?>(null);

        public Task<EpisodeWriteStatus> RecordAsync(Guid sessionId, CameraEpisode episode, CancellationToken ct = default)
        {
            lock (Recorded)
            {
                Recorded.Add(episode);
            }

            return Task.FromResult(EpisodeWriteStatus.Recorded);
        }

        public Task<IReadOnlyCollection<Guid>> FindEndedAsync(IReadOnlyCollection<Guid> sessionIds, CancellationToken ct = default) =>
            Task.FromResult<IReadOnlyCollection<Guid>>([]);
    }
}
