using System.Globalization;
using System.Text;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Monitoring;
using AIGuard.Domain.Enums;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging.Abstractions;
using MsOptions = Microsoft.Extensions.Options.Options;

namespace AIGuard.Deney2Replay;

/// <summary>Sistemin bir olayı, saniye olarak videonun başından.</summary>
public sealed record ReplayEvent(EventType Type, double StartSec, double EndSec);

/// <summary>Bir oturumun tekrar oynatma sonucu.</summary>
/// <param name="Events">Etiketlerle karşılaştırılan türler (<see cref="ReplayRunner.LabelTypes"/>), başlangıca göre sıralı.</param>
/// <param name="Other">Diğer türlerin sayısı (ör. MONITORING_GAP; süreç içinde beklenmiyor).</param>
public sealed record ReplayResult(string SessionId, IReadOnlyList<ReplayEvent> Events, IReadOnlyDictionary<string, int> Other);

/// <summary>
/// Ölçümleri API'deki gerçek kurallardan geçirir (D7, K-61): <see cref="CameraMonitor"/> (kare akışı, telefon
/// zamanlaması, SPEECH, S-24) ve oturum bitişinde <see cref="CameraEpisodeCloser"/>. Görüntü servisi önceden
/// hesaplanmış ölçümü döndüren sahte; depolama bölümleri bellekte topluyor. Veritabanı yok.
/// </summary>
/// <remarks>
/// Zaman: satırın <c>t</c>'si, sabit bir başlangıç anına eklenerek alınma anı oluyor (tarayıcıda sunucunun aldığı an).
/// Kimlik kontrolü yapılmıyor: şifreleme anahtarı "yok" verildiği için CameraMonitor o oturumda kimliği kapatıyor
/// (Deney 2 rıza metni, README D7 notu 7). Eşikler <see cref="CameraMonitorOptions"/> varsayılanları; değiştirilmiyor.
/// </remarks>
public static class ReplayRunner
{
    public static readonly IReadOnlyList<EventType> LabelTypes =
        [EventType.FACE_MISSING, EventType.MULTIPLE_FACES, EventType.GAZE_AWAY, EventType.PHONE, EventType.SPEECH];

    private static readonly DateTimeOffset T0 = new(2026, 1, 1, 0, 0, 0, TimeSpan.Zero);
    private static readonly byte[] Placeholder = [0xFF, 0xD8, 0xFF];

    public static async Task<ReplayResult> RunAsync(MeasurementFile file, CameraMonitorOptions? options = null)
    {
        var o = MsOptions.Create(options ?? new CameraMonitorOptions());
        var store = new CameraMonitorStore();
        var vision = new ReplayVision();
        var audio = new ReplayAudio();
        var storage = new MemoryStorage();
        var scopes = new ServiceCollection().AddScoped<ICameraMonitorStorage>(_ => storage).BuildServiceProvider()
            .GetRequiredService<IServiceScopeFactory>();
        var monitor = new CameraMonitor(store, vision, audio, () => storage, () => false, o, NullLogger<CameraMonitor>.Instance);
        var closer = new CameraEpisodeCloser(store, () => storage, scopes, o, TimeProvider.System, NullLogger<CameraEpisodeCloser>.Instance);
        var session = Guid.NewGuid();

        foreach (var item in file.Items)
        {
            switch (item)
            {
                case FrameLine frame:
                    vision.Next = frame;
                    await monitor.AnalyzeFrameAsync(session, Placeholder, T0.AddSeconds(frame.T));
                    break;

                case AudioLine chunk:
                    audio.Next = chunk;
                    await monitor.AnalyzeAudioAsync(session, Placeholder, AudioFormat.WebM, T0.AddSeconds(chunk.T));
                    break;
            }
        }

        // Kaydın sonu teslim gibi: açık bölümler son ölçümlerine göre yazılıyor (sessionEnd).
        await closer.CloseSessionAsync(session);

        var events = new List<ReplayEvent>();
        var other = new SortedDictionary<string, int>(StringComparer.Ordinal);
        foreach (var e in storage.Recorded)
        {
            if (LabelTypes.Contains(e.Type))
            {
                var start = (e.StartedAt - T0).TotalSeconds;
                events.Add(new ReplayEvent(e.Type, start, start + e.DurationSec));
            }
            else
            {
                other[e.Type.ToString()] = other.GetValueOrDefault(e.Type.ToString()) + 1;
            }
        }

        events.Sort((a, b) => a.StartSec != b.StartSec ? a.StartSec.CompareTo(b.StartSec) : a.Type.CompareTo(b.Type));
        return new ReplayResult(file.SessionId, events, other);
    }

    /// <summary>Etiket dosyasıyla aynı biçim: <c>session_id,event_type,start_sec,end_sec</c> (K-56).</summary>
    public static string ToCsv(ReplayResult result)
    {
        var sb = new StringBuilder("session_id,event_type,start_sec,end_sec\n");
        foreach (var e in result.Events)
        {
            sb.Append(result.SessionId).Append(',').Append(e.Type).Append(',')
                .Append(Seconds(e.StartSec)).Append(',').Append(Seconds(e.EndSec)).Append('\n');
        }

        return sb.ToString();
    }

    private static string Seconds(double value) => Math.Round(value, 3).ToString("0.0##", CultureInfo.InvariantCulture);

    /// <summary>Sıradaki karenin ölçümünü döndürür; telefon yalnızca CameraMonitor istediyse.</summary>
    private sealed class ReplayVision : IFrameAnalysisService
    {
        public FrameLine? Next { get; set; }

        public Task<FrameAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] frame, DateTimeOffset ts, bool phone, float[]? referenceVector, CancellationToken ct = default)
        {
            var f = Next ?? throw new InvalidOperationException("Kare ölçümü verilmedi.");
            Next = null;
            if (f.InvalidImage)
            {
                return Task.FromResult(FrameAnalysisResult.InvalidImage());
            }

            return Task.FromResult(FrameAnalysisResult.Ok(new FrameMeasurement(
                f.FaceCount, f.Yaw, f.Pitch, f.GazeAway,
                phone ? new PhoneReading(f.PhoneDetected, f.PhoneConfidence) : null,
                null,
                null)));
        }
    }

    private sealed class ReplayAudio : IAudioAnalysisService
    {
        public AudioLine? Next { get; set; }

        public Task<AudioAnalysisResult> AnalyzeAsync(
            Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset ts, CancellationToken ct = default)
        {
            var a = Next ?? throw new InvalidOperationException("Ses ölçümü verilmedi.");
            Next = null;
            return Task.FromResult(a.InvalidAudio
                ? AudioAnalysisResult.InvalidAudio()
                : AudioAnalysisResult.Ok(new AudioMeasurement(a.Speech, a.Prob, a.SpeechSec, a.DurationSec)));
        }
    }

    private sealed class MemoryStorage : ICameraMonitorStorage
    {
        public List<CameraEpisode> Recorded { get; } = [];

        public Task<float[]?> LoadReferenceVectorAsync(Guid sessionId, CancellationToken ct = default) =>
            Task.FromResult<float[]?>(null);

        public Task<EpisodeWriteStatus> RecordAsync(Guid sessionId, CameraEpisode episode, CancellationToken ct = default)
        {
            Recorded.Add(episode);
            return Task.FromResult(EpisodeWriteStatus.Recorded);
        }

        public Task<IReadOnlyCollection<Guid>> FindEndedAsync(IReadOnlyCollection<Guid> sessionIds, CancellationToken ct = default) =>
            Task.FromResult<IReadOnlyCollection<Guid>>([]);
    }
}
