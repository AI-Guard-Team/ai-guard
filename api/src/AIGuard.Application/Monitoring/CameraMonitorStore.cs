using System.Collections.Concurrent;

namespace AIGuard.Application.Monitoring;

/// <summary>
/// Bir oturumun kamera ve ses izleme durumu; yalnızca bellekte (API tek örnek, S-17). Alanlara <see cref="Sync"/>
/// kilidi altında erişilmeli; kilit görüntü servisi çağrısı ve veritabanı yazımı sırasında tutulmuyor
/// (teslim oturum satırını kilitleyip bu kilidi bekleyebildiği için, K-45). Kare ve ses istekleri aynı durumu
/// paylaşıyor ve paralel gelebiliyor (K-52).
/// </summary>
public sealed class CameraSessionState(CameraMonitorOptions options, DateTimeOffset createdAt)
{
    public object Sync { get; } = new();

    public CameraEpisodeTracker Tracker { get; } = new(options);

    /// <summary>SPEECH bölümleri (D5, K-52).</summary>
    public SpeechEpisodeTracker Speech { get; } = new(options);

    /// <summary>S-24: kareler gelirken ses gelmeyen aralık (K-52).</summary>
    public AudioPresenceTracker AudioPresence { get; } = new(options);

    /// <summary>Son kare ya da ses isteğinin anı (sonucu ne olursa olsun); boşta silme buna bakıyor.</summary>
    public DateTimeOffset LastActivityAt { get; private set; } = createdAt;

    public void Touch(DateTimeOffset at)
    {
        if (at > LastActivityAt)
        {
            LastActivityAt = at;
        }
    }

    /// <summary>Son gerçek telefon ölçümünün anı; yalnızca phone sonucu gelince güncelleniyor.</summary>
    public DateTimeOffset? LastPhoneAt { get; set; }

    /// <summary>Son gerçek kimlik ölçümünün anı; yalnızca matched true/false gelince güncelleniyor.</summary>
    public DateTimeOffset? LastIdentityAt { get; set; }

    /// <summary>Telefon kontrolü isteyen bir istek yolda; aynı anda gelen kare aynı kontrolü tekrar istemiyor.</summary>
    public bool PhoneInFlight { get; set; }

    public bool IdentityInFlight { get; set; }

    /// <summary>Adayın referans vektörü: oturumda bir kez çözülüyor, yalnızca bellekte; oturum bitince siliniyor.</summary>
    public float[]? Reference { get; set; }

    /// <summary>Vektör yüklenemedi (şablon yok ya da çözülemedi); bu oturumda kimlik kontrolü yapılmıyor.</summary>
    public bool ReferenceUnavailable { get; set; }

    /// <summary>Oturum kapandı; geç gelen sonuçlar atılıyor, durum yeniden oluşturulmuyor.</summary>
    public bool Closed { get; private set; }

    /// <summary>Görüntü servisi kareye yanıt vermiyor.</summary>
    public MonitoringGap? Gap { get; set; }

    /// <summary>Görüntü servisi ses parçasına yanıt vermiyor; kamera boşluğundan ayrı (K-52).</summary>
    public MonitoringGap? AudioGap { get; set; }

    /// <summary>Kamera ya da ses tarafında yazılmamış bir bölüm ya da boşluk var mı.</summary>
    public bool HasOpen => Tracker.HasOpen || Gap is not null || Speech.HasOpen || AudioGap is not null || AudioPresence.HasOpen;

    /// <summary>Oturumu kapatır ve vektörü bellekten siler.</summary>
    public void Close()
    {
        Closed = true;
        WipeReference();
    }

    public void WipeReference()
    {
        if (Reference is not null)
        {
            Array.Clear(Reference);
            Reference = null;
        }
    }
}

/// <summary>Oturum başına kamera izleme durumları; uygulama boyunca tek (singleton).</summary>
public sealed class CameraMonitorStore
{
    private readonly ConcurrentDictionary<Guid, CameraSessionState> _sessions = new();

    public int Count => _sessions.Count;

    public CameraSessionState GetOrAdd(Guid sessionId, CameraMonitorOptions options, DateTimeOffset now) =>
        _sessions.GetOrAdd(sessionId, _ => new CameraSessionState(options, now));

    public bool TryGet(Guid sessionId, out CameraSessionState state) => _sessions.TryGetValue(sessionId, out state!);

    public IReadOnlyList<KeyValuePair<Guid, CameraSessionState>> Snapshot() => _sessions.ToArray();

    /// <summary>Yalnızca verilen durum hâlâ kayıtlıysa siler (arada yenisi oluşturulduysa ona dokunmaz).</summary>
    public void Remove(Guid sessionId, CameraSessionState state)
    {
        if (_sessions.TryRemove(new KeyValuePair<Guid, CameraSessionState>(sessionId, state)))
        {
            lock (state.Sync)
            {
                state.Close();
            }
        }
    }

    /// <summary>Durumu siler; vektör bellekten temizleniyor, yolda olan istek sonucunu atıyor.</summary>
    public void Remove(Guid sessionId)
    {
        if (_sessions.TryRemove(sessionId, out var state))
        {
            lock (state.Sync)
            {
                state.Close();
            }
        }
    }
}
