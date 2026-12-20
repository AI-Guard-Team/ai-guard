using AIGuard.Application.Abstractions;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace AIGuard.Application.Monitoring;

/// <summary>
/// Sınav sırası kamera karesi (D4, K-45) ve ses parçasının (D5, K-52) analizi: görevleri zamanlar, görüntü servisini
/// çağırır, ölçümü olay kurallarına (<see cref="CameraEpisodeTracker"/>, <see cref="SpeechEpisodeTracker"/>) verir,
/// biten bölümleri ve MONITORING_GAP'i yazar. Kare ve ses gelişi S-24 kuralına (<see cref="AudioPresenceTracker"/>) da
/// gidiyor.
/// </summary>
/// <remarks>
/// Çağrı istek içinde, senkron (S4'teki tarayıcı bir önceki kare gitmeden yenisini göndermiyor; zaman aşımı
/// <see cref="CameraMonitorOptions.VisionTimeoutSeconds"/>). Kare ve ses yalnızca bellekte; kanıt karesi ancak olay
/// yazılırsa saklanıyor, ses hiç saklanmıyor. Ses parçaları beklenmeden gönderildiği için aynı oturumun iki ses
/// isteği ve bir kare isteği aynı anda yolda olabilir; hepsi aynı oturum kilidini kısa süreyle alıyor.
/// Günlüğe yalnızca oturum kimliği, olay türü, HTTP durumu ve hata kodu yazılıyor; görüntü, ses, vektör ve skor yok (K-27).
///
/// Depolama (kanıt deposu ve şifreleyici) <see cref="CameraEpisodeCloser"/>'daki gibi yalnızca yazılacak bölüm ya da
/// kimlik vektörü gerektiğinde çözümleniyor: şifreleme anahtarı olmayan bilgisayarda kare, ses ve izin uçları
/// (aynı controller) açılabilsin (K-26).
/// </remarks>
public sealed class CameraMonitor(
    CameraMonitorStore store,
    IFrameAnalysisService vision,
    IAudioAnalysisService audio,
    Func<ICameraMonitorStorage> storage,
    EncryptionKeyConfigured encryptionKeyConfigured,
    IOptions<CameraMonitorOptions> options,
    ILogger<CameraMonitor> logger) : IMediaAnalyzer
{
    public async Task AnalyzeFrameAsync(Guid sessionId, byte[] image, DateTimeOffset receivedAt, CancellationToken ct = default)
    {
        var o = options.Value;
        var state = store.GetOrAdd(sessionId, o, receivedAt);

        bool phone, identity;
        IReadOnlyList<CameraEpisode> presence;
        lock (state.Sync)
        {
            if (state.Closed)
            {
                return;
            }

            state.Touch(receivedAt);

            // S-24: kare oturumun sürdüğünü gösteriyor; ses gelmiyorsa ses boşluğu açılıyor (analiz sonucundan bağımsız).
            var hadNoAudio = state.AudioPresence.HasOpen;
            presence = state.AudioPresence.OnFrame(receivedAt);
            if (!hadNoAudio && state.AudioPresence.HasOpen)
            {
                logger.LogWarning("Ses parçası gelmiyor: oturum {SessionId}", sessionId);
            }

            // Son kontrol zamanı yalnızca gerçek ölçüm gelince ilerliyor; "yolda" işareti aynı kontrolün
            // eşzamanlı iki istekte birden istenmesini engelliyor.
            phone = !state.PhoneInFlight && (state.LastPhoneAt is not { } lastPhone || receivedAt - lastPhone >= o.PhoneInterval);
            identity = !state.ReferenceUnavailable && !state.IdentityInFlight
                && (state.LastIdentityAt is not { } lastIdentity || receivedAt - lastIdentity >= o.IdentityInterval);
            state.PhoneInFlight |= phone;
            state.IdentityInFlight |= identity;
        }

        try
        {
            // Kapanan S-24 boşluğu (kareler kesilip yeniden geldi) analizi beklemeden yazılıyor; analiz hatası ya da
            // tarayıcı iptali onu kaybettirmesin. Yazım hata verirse "yolda" işaretleri finally'de kalkıyor.
            await WriteAsync(sessionId, presence);

            var reference = identity ? await ReferenceAsync(sessionId, state, ct) : null;
            var result = await vision.AnalyzeAsync(sessionId, image, receivedAt, phone, reference, ct);

            var episodes = new List<CameraEpisode>();
            lock (state.Sync)
            {
                if (state.Closed)
                {
                    return;
                }

                switch (result.Status)
                {
                    case FrameAnalysisStatus.Ok:
                        Measured(sessionId, state, result.Measurement!, receivedAt, phone, reference is not null, episodes);
                        break;

                    case FrameAnalysisStatus.Unavailable:
                        Failed(sessionId, state, result, receivedAt, episodes);
                        break;

                    // INVALID_IMAGE adayın karesi: boşluk değil, bölümlere de dokunmuyor; kare atlanıyor.
                    case FrameAnalysisStatus.InvalidImage:
                        break;
                }
            }

            await WriteAsync(sessionId, episodes);
        }
        finally
        {
            lock (state.Sync)
            {
                state.PhoneInFlight &= !phone;
                state.IdentityInFlight &= !identity;
            }
        }
    }

    /// <summary>
    /// Ses parçası (D5, K-52): S-24 boşluğunu kapatır, görüntü servisini çağırır, ölçümü SPEECH kuralına verir; servis
    /// yanıt vermezse ses kaynaklı MONITORING_GAP. 422 INVALID_AUDIO adayın parçası: boşluk değil, parça atlanıyor,
    /// SPEECH bölümünü ne kesiyor ne sürdürüyor.
    /// </summary>
    public async Task AnalyzeAudioAsync(Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset receivedAt, CancellationToken ct = default)
    {
        var o = options.Value;
        var state = store.GetOrAdd(sessionId, o, receivedAt);

        IReadOnlyList<CameraEpisode> presence;
        lock (state.Sync)
        {
            if (state.Closed)
            {
                return;
            }

            state.Touch(receivedAt);

            // S-24: ses geldi (analiz sonucu ne olursa olsun); açık "ses yok" boşluğu süresiyle kapanıyor.
            presence = state.AudioPresence.OnAudio(receivedAt);
            if (presence.Count > 0)
            {
                logger.LogInformation("Ses parçaları yeniden geliyor: oturum {SessionId}", sessionId);
            }
        }

        await WriteAsync(sessionId, presence);

        var result = await audio.AnalyzeAsync(sessionId, chunk, format, receivedAt, ct);

        var episodes = new List<CameraEpisode>();
        lock (state.Sync)
        {
            if (state.Closed)
            {
                return;
            }

            switch (result.Status)
            {
                case AudioAnalysisStatus.Ok:
                    // Bu parçadan sonra açılmış bir boşluğu, geç gelen eski bir başarılı sonuç kapatmasın.
                    if (state.AudioGap is { } gap && receivedAt >= gap.StartedAt)
                    {
                        episodes.Add(gap.Recover(receivedAt, o.StaleAfter));
                        state.AudioGap = null;
                        logger.LogInformation("Ses analizi yeniden çalışıyor: oturum {SessionId}", sessionId);
                    }

                    episodes.AddRange(state.Speech.Apply(receivedAt, result.Measurement!));
                    break;

                case AudioAnalysisStatus.Unavailable:
                    state.AudioGap = Fail(state.AudioGap, receivedAt,
                        () => MonitoringGap.AudioService(receivedAt, result.HttpStatus, result.Code), episodes, out var opened);
                    if (opened)
                    {
                        // Her parça için değil, boşluk başına bir uyarı.
                        logger.LogWarning("Ses analizi yapılamıyor: oturum {SessionId}, HTTP {Status}, kod {Code}",
                            sessionId, result.HttpStatus?.ToString() ?? "(yanıt yok)", result.Code ?? "(yok)");
                    }

                    break;

                // INVALID_AUDIO adayın parçası: boşluk değil, SPEECH bölümüne de dokunmuyor; parça atlanıyor.
                case AudioAnalysisStatus.InvalidAudio:
                    break;
            }
        }

        await WriteAsync(sessionId, episodes);
    }

    /// <summary>Bölümleri kilit dışında yazar; ölçülmüş bölüm tarayıcı iptaliyle kaybolmasın diye iptalsiz.</summary>
    private async Task WriteAsync(Guid sessionId, IReadOnlyList<CameraEpisode> episodes)
    {
        if (episodes.Count > 0)
        {
            await CameraEpisodeWriter.WriteAsync(store, storage(), logger, sessionId, episodes, CancellationToken.None);
        }
    }

    private void Measured(
        Guid sessionId, CameraSessionState state, FrameMeasurement m, DateTimeOffset at, bool phone, bool identity, List<CameraEpisode> episodes)
    {
        var o = options.Value;
        if (state.Gap is { } gap)
        {
            // Kareler arada kesildiyse boşluk son başarısız karede bitmiş sayılıyor (kesinti CONNECTION_LOST'un işi).
            episodes.Add(gap.Recover(at, o.StaleAfter));
            state.Gap = null;
            logger.LogInformation("Kamera analizi yeniden çalışıyor: oturum {SessionId}", sessionId);
        }

        // Uzun aradan sonra gelen ölçüm eski serileri sürdürmüyor.
        if (state.Tracker.IsStale(at))
        {
            episodes.AddRange(state.Tracker.CloseAll(EpisodeEnd.Stale));
        }

        if (phone && m.Phone is not null)
        {
            state.LastPhoneAt = at;
        }

        if (identity && m.Identity is not null)
        {
            state.LastIdentityAt = at;
        }

        episodes.AddRange(state.Tracker.Apply(at, m));
    }

    private void Failed(Guid sessionId, CameraSessionState state, FrameAnalysisResult result, DateTimeOffset at, List<CameraEpisode> episodes)
    {
        state.Gap = Fail(state.Gap, at, () => MonitoringGap.Camera(at, result.HttpStatus, result.Code), episodes, out var opened);
        if (opened)
        {
            // Her kare için değil, boşluk başına bir uyarı.
            logger.LogWarning("Kamera analizi yapılamıyor: oturum {SessionId}, HTTP {Status}, kod {Code}",
                sessionId, result.HttpStatus?.ToString() ?? "(yanıt yok)", result.Code ?? "(yok)");
        }
    }

    /// <summary>
    /// Başarısız ölçüm: boşluk yoksa açılıyor, varsa sürüyor. Ölçümler arada kesildiyse ve servis hâlâ yanıt vermiyorsa
    /// önceki boşluk son başarısız ölçümde kapanıp yenisi açılıyor. Kamera ve ses boşlukları aynı kuralla (K-45, K-52).
    /// </summary>
    private MonitoringGap Fail(MonitoringGap? gap, DateTimeOffset at, Func<MonitoringGap> open, List<CameraEpisode> episodes, out bool opened)
    {
        if (gap is not null && gap.IsStale(at, options.Value.StaleAfter))
        {
            episodes.Add(gap.CloseAtLastFailure(EpisodeEnd.Stale));
            gap = null;
        }

        opened = gap is null;
        if (gap is null)
        {
            return open();
        }

        gap.Fail(at);
        return gap;
    }

    /// <summary>Vektör oturumda bir kez çözülüyor; yalnızca kimlik kontrolünü üstlenen istek buraya giriyor.</summary>
    private async Task<float[]?> ReferenceAsync(Guid sessionId, CameraSessionState state, CancellationToken ct)
    {
        lock (state.Sync)
        {
            if (state.Reference is not null)
            {
                return state.Reference;
            }
        }

        if (!encryptionKeyConfigured())
        {
            // Şifreleme anahtarı tanımlı değil (K-26): vektör çözülemez, oturumda kimlik kontrolü yapılmıyor.
            // Kare yine analiz ediliyor; aksi hâlde her kare 500 alırdı. Yalnızca bu durum ayırt ediliyor; depolama
            // çözümlemesi ve vektör yüklemesindeki başka hatalar aşağıda yakalanmadan yükseliyor.
            lock (state.Sync)
            {
                state.ReferenceUnavailable = true;
            }

            logger.LogWarning("Kimlik kontrolü yapılamıyor, şifreleme anahtarı tanımlı değil: oturum {SessionId}", sessionId);
            return null;
        }

        var vector = await storage().LoadReferenceVectorAsync(sessionId, ct);
        lock (state.Sync)
        {
            if (state.Closed)
            {
                if (vector is not null)
                {
                    Array.Clear(vector);
                }

                return null;
            }

            if (vector is null)
            {
                state.ReferenceUnavailable = true;
                logger.LogWarning("Kimlik kontrolü yapılamıyor, referans vektör yok ya da çözülemedi: oturum {SessionId}", sessionId);
                return null;
            }

            state.Reference = vector;
            return vector;
        }
    }
}

/// <summary>Bölümleri sırayla yazar; oturum kapanmışsa durumu siler.</summary>
internal static class CameraEpisodeWriter
{
    public static async Task WriteAsync(
        CameraMonitorStore store, ICameraMonitorStorage storage, ILogger logger, Guid sessionId,
        IReadOnlyList<CameraEpisode> episodes, CancellationToken ct)
    {
        foreach (var episode in episodes)
        {
            var status = await storage.RecordAsync(sessionId, episode, ct);
            switch (status)
            {
                case EpisodeWriteStatus.Recorded:
                    logger.LogInformation("İzleme olayı yazıldı: oturum {SessionId}, {Type}", sessionId, episode.Type);
                    break;

                case EpisodeWriteStatus.SessionClosed:
                    // Oturum arada kapandı (ör. iptal); kalan bölümler de yazılamaz.
                    store.Remove(sessionId);
                    return;

                default:
                    logger.LogWarning("İzleme olayı yazılamadı: oturum {SessionId}, {Type}", sessionId, episode.Type);
                    break;
            }
        }
    }
}
