using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Domain.Enums;

namespace AIGuard.Application.Monitoring;

/// <summary>
/// Bir oturumun ses ölçümlerinden SPEECH bölümleri üretir (D5, K-52; docs/contracts.md 6. bölüm). Durumu tek oturuma
/// ait; iş parçacığı güvenli değil, çağıran kilitler. G/Ç yok.
/// </summary>
/// <remarks>
/// <list type="bullet">
/// <item>Art arda en az <see cref="CameraMonitorOptions.SpeechMinChunks"/> (2) parçada <c>speech = true</c> olunca
/// bölüm başlar; tek parçalık konuşma olay değil. <c>speech = true</c> sürdükçe devam eder, <c>speech = false</c>
/// gelince biter; eşiğe ulaşmamış seri olay olmadan atılır.</item>
/// <item>Parçanın aralığı <c>[alınma anı − durationSec, alınma anı]</c>: tarayıcı parçayı kayıt bitince gönderiyor.
/// <c>startedAt</c> ilk konuşma parçasının başı, süre son konuşma parçasının alınma anına kadar.</item>
/// <item>Kesilme süresi (10 sn) boyunca ölçüm gelmediyse eski seri sürdürülmüyor (kameradaki kural).</item>
/// <item>Önceki ölçümden eski bir parçanın sonucu yok sayılıyor: tarayıcı ses parçasını öncekini beklemeden
/// gönderiyor, iki istek yolda olabilir ve sonuçları ters sırada gelebilir.</item>
/// </list>
/// INVALID_AUDIO ve servis hatası buraya hiç gelmiyor; bölümü ne kesiyor ne sürdürüyor (CameraMonitor).
/// </remarks>
public sealed class SpeechEpisodeTracker(CameraMonitorOptions options)
{
    private Run? _run;

    /// <summary>Son kabul edilen ölçümün (parçanın alınma anı).</summary>
    public DateTimeOffset? LastMeasurementAt { get; private set; }

    /// <summary>Henüz kapanmamış (eşiğe ulaşmış ya da ulaşmamış) bir konuşma serisi var mı.</summary>
    public bool HasOpen => _run is not null;

    public bool IsStale(DateTimeOffset now) =>
        HasOpen && LastMeasurementAt is { } last && now - last >= options.StaleAfter;

    /// <param name="at">Parçanın sunucuda alınma anı.</param>
    public IReadOnlyList<CameraEpisode> Apply(DateTimeOffset at, AudioMeasurement m)
    {
        if (LastMeasurementAt is { } last && at < last)
        {
            return [];
        }

        var closed = new List<CameraEpisode>();
        if (IsStale(at))
        {
            Emit(closed, Close(EpisodeEnd.Stale));
        }

        LastMeasurementAt = at;
        if (m.Speech)
        {
            (_run ??= new Run(at - TimeSpan.FromSeconds(m.DurationSec))).Extend(at, m);
        }
        else
        {
            Emit(closed, Close(EpisodeEnd.Condition));
        }

        return closed;
    }

    /// <summary>Açık seriyi son konuşma parçasına göre kapatır; eşiğe ulaşmamışsa atılır.</summary>
    public IReadOnlyList<CameraEpisode> CloseAll(string closedBy)
    {
        var closed = new List<CameraEpisode>();
        Emit(closed, Close(closedBy));
        return closed;
    }

    private CameraEpisode? Close(string closedBy)
    {
        var run = _run;
        _run = null;
        if (run is null || run.Chunks < options.SpeechMinChunks)
        {
            return null;
        }

        return new CameraEpisode(
            EventType.SPEECH,
            run.Start,
            Math.Max(0, (run.Last - run.Start).TotalSeconds),
            Math.Clamp(run.MaxProb, 0, 1),
            JsonSerializer.Serialize(new
            {
                chunks = run.Chunks,
                speechSec = Math.Round(run.SpeechSec, 4),
                maxProb = Math.Round(run.MaxProb, 4),
                closedBy,
            }),
            null);
    }

    private static void Emit(List<CameraEpisode> closed, CameraEpisode? episode)
    {
        if (episode is not null)
        {
            closed.Add(episode);
        }
    }

    /// <summary>Art arda konuşma parçaları.</summary>
    private sealed class Run(DateTimeOffset start)
    {
        /// <summary>İlk konuşma parçasının başı.</summary>
        public DateTimeOffset Start { get; } = start;

        /// <summary>Son konuşma parçasının alınma anı.</summary>
        public DateTimeOffset Last { get; private set; } = start;

        public int Chunks { get; private set; }

        public double SpeechSec { get; private set; }

        public double MaxProb { get; private set; }

        public void Extend(DateTimeOffset at, AudioMeasurement m)
        {
            Chunks++;
            Last = at;
            SpeechSec += m.SpeechSec;
            MaxProb = Math.Max(MaxProb, m.Prob);
        }
    }
}
