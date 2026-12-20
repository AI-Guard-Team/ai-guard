namespace AIGuard.Application.Monitoring;

/// <summary>
/// S-24: kareler gelirken ses parçası gelmeyen oturum (D5, K-52). Ses kaynaklı MONITORING_GAP üretir. Durumu tek
/// oturuma ait; iş parçacığı güvenli değil, çağıran kilitler. G/Ç yok.
/// </summary>
/// <remarks>
/// <list type="bullet">
/// <item>Başlangıç noktası: son alınan ses parçası ya da kare akışının (yeniden) başladığı an, hangisi yeniyse. Ses
/// parçasının analiz sonucu önemli değil (INVALID_AUDIO ve servis hatası da "ses geldi"; o boşluk ayrı).</item>
/// <item>Bir kare geldiğinde başlangıç noktasından bu yana <see cref="CameraMonitorOptions.AudioMissingAfterSeconds"/>
/// (10 sn) geçtiyse boşluk açılır (sınır değerde açılır); başlangıcı başlangıç noktası.</item>
/// <item>Ses gelince süresiyle tek kayıt (<c>recovered</c>). Kareler kesilirse (kesilme süresi) ya da oturum biterse
/// son karede kapanır. Kare de gelmiyorsa boşluk açılmaz: bu CONNECTION_LOST'un işi.</item>
/// <item>Kareler kesilip yeniden gelince (izin bekledi, bağlantı koptu) başlangıç noktası sıfırlanır; kesinti ve
/// izinsiz süre ses boşluğuna eklenmez, PERMISSION_REVOKED ile çakışmaz.</item>
/// </list>
/// </remarks>
public sealed class AudioPresenceTracker(CameraMonitorOptions options)
{
    private DateTimeOffset? _lastFrameAt;
    private DateTimeOffset _streamSince;
    private DateTimeOffset? _lastAudioAt;

    public MonitoringGap? Gap { get; private set; }

    public bool HasOpen => Gap is not null;

    /// <summary>Kare alındı (analiz sonucundan bağımsız; kare oturumun sürdüğünü gösteriyor).</summary>
    public IReadOnlyList<CameraEpisode> OnFrame(DateTimeOffset at)
    {
        if (_lastFrameAt is { } previous && at < previous)
        {
            return [];
        }

        var closed = new List<CameraEpisode>();
        if (_lastFrameAt is not { } last || at - last >= options.StaleAfter)
        {
            // Kare akışı (yeniden) başladı: açık boşluk son karede bitmiş sayılıyor, sayaç baştan.
            if (Gap is { } stale)
            {
                closed.Add(stale.CloseAtLastFailure(EpisodeEnd.Stale));
                Gap = null;
            }

            _streamSince = at;
        }

        _lastFrameAt = at;
        if (Gap is { } gap)
        {
            gap.Fail(at);
            return closed;
        }

        var since = _lastAudioAt is { } audio && audio > _streamSince ? audio : _streamSince;
        if (at - since >= options.AudioMissingAfter)
        {
            Gap = MonitoringGap.NoAudio(since, at);
        }

        return closed;
    }

    /// <summary>Ses parçası alındı (analiz sonucundan bağımsız).</summary>
    public IReadOnlyList<CameraEpisode> OnAudio(DateTimeOffset at)
    {
        if (_lastAudioAt is not { } last || at > last)
        {
            _lastAudioAt = at;
        }

        if (Gap is not { } gap)
        {
            return [];
        }

        Gap = null;
        return [gap.Recover(at, options.StaleAfter)];
    }

    /// <summary>Temizlik turu: kareler kesilme süresi boyunca gelmediyse açık boşluk son karede kapanır.</summary>
    public CameraEpisode? CloseIfStale(DateTimeOffset now)
    {
        if (Gap is not { } gap || !gap.IsStale(now, options.StaleAfter))
        {
            return null;
        }

        Gap = null;
        return gap.CloseAtLastFailure(EpisodeEnd.Stale);
    }

    /// <summary>Oturum bitişi: açık boşluk son karede kapanır.</summary>
    public CameraEpisode? Close(string closedBy)
    {
        if (Gap is not { } gap)
        {
            return null;
        }

        Gap = null;
        return gap.CloseAtLastFailure(closedBy);
    }
}
