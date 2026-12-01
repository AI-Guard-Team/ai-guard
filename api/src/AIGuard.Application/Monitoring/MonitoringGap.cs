using System.Text.Json.Nodes;
using AIGuard.Domain.Enums;

namespace AIGuard.Application.Monitoring;

/// <summary>
/// İzlenemeyen aralık: ilk başarısız ölçümden itibaren tek bölüm, bitişte süresiyle tek MONITORING_GAP (K-45, K-52).
/// Kaynağa göre ayrı bölümler: kamera ve ses ayrı ayrı düzeliyor; payload'daki <c>component</c> hangisi olduğunu söylüyor.
/// </summary>
public sealed class MonitoringGap
{
    /// <summary>S-24: kareler gelirken ses parçası gelmiyor (payload'daki <c>code</c>).</summary>
    public const string NoAudioCode = "NO_AUDIO";

    private readonly string _countKey;

    private MonitoringGap(
        string component, string countKey, DateTimeOffset startedAt, DateTimeOffset lastFailureAt, int? httpStatus, string? code)
    {
        Component = component;
        _countKey = countKey;
        StartedAt = startedAt;
        LastFailureAt = lastFailureAt;
        HttpStatus = httpStatus;
        Code = code;
    }

    /// <summary>Görüntü servisi kareye yanıt vermedi (K-45).</summary>
    public static MonitoringGap Camera(DateTimeOffset at, int? httpStatus, string? code) =>
        new("camera", "failedFrames", at, at, httpStatus, code);

    /// <summary>Görüntü servisi ses parçasına yanıt vermedi (K-52).</summary>
    public static MonitoringGap AudioService(DateTimeOffset at, int? httpStatus, string? code) =>
        new("audio", "failedChunks", at, at, httpStatus, code);

    /// <summary>
    /// S-24: <paramref name="since"/> (son ses parçası ya da kare akışının başladığı an) sonrası ses gelmedi; boşluğu
    /// fark eden kare <paramref name="frameAt"/>.
    /// </summary>
    public static MonitoringGap NoAudio(DateTimeOffset since, DateTimeOffset frameAt) =>
        new("audio", "framesWithoutAudio", since, frameAt, null, NoAudioCode);

    /// <summary><c>camera</c> ya da <c>audio</c>.</summary>
    public string Component { get; }

    public DateTimeOffset StartedAt { get; }

    /// <summary>Son başarısız ölçüm (S-24'te ses gelmeden alınan son kare).</summary>
    public DateTimeOffset LastFailureAt { get; private set; }

    /// <summary>Başarısız kare / parça sayısı (S-24'te sessiz kare sayısı).</summary>
    public int Count { get; private set; } = 1;

    /// <summary>İlk hatanın durumu ve kodu; değerlendirici boşluğun nedenini görsün.</summary>
    public int? HttpStatus { get; }

    public string? Code { get; }

    public void Fail(DateTimeOffset at)
    {
        Count++;
        if (at > LastFailureAt)
        {
            LastFailureAt = at;
        }
    }

    /// <summary>Son başarısız ölçümden bu yana kesilme süresi geçti mi (ölçümler arada kesildi).</summary>
    public bool IsStale(DateTimeOffset now, TimeSpan staleAfter) => now - LastFailureAt >= staleAfter;

    /// <summary>
    /// Başarılı ölçümle kapanış: <paramref name="at"/>'te biter; ölçümler arada kesildiyse son başarısız ölçümde
    /// (kesinti CONNECTION_LOST'un işi).
    /// </summary>
    public CameraEpisode Recover(DateTimeOffset at, TimeSpan staleAfter) =>
        IsStale(at, staleAfter) ? ToEpisode(LastFailureAt, EpisodeEnd.Stale) : ToEpisode(at, EpisodeEnd.Recovered);

    /// <summary>Kesilme ya da oturum bitişi: son başarısız ölçümde biter.</summary>
    public CameraEpisode CloseAtLastFailure(string closedBy) => ToEpisode(LastFailureAt, closedBy);

    private CameraEpisode ToEpisode(DateTimeOffset end, string closedBy)
    {
        var payload = new JsonObject
        {
            ["component"] = Component,
            [_countKey] = Count,
            ["status"] = HttpStatus,
            ["code"] = Code,
            ["closedBy"] = closedBy,
        };
        return new CameraEpisode(
            EventType.MONITORING_GAP, StartedAt, Math.Max(0, (end - StartedAt).TotalSeconds), null, payload.ToJsonString(), null);
    }
}
