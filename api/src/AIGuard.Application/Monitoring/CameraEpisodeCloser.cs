using AIGuard.Application.Abstractions;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace AIGuard.Application.Monitoring;

/// <summary>
/// Kamera (K-45) ve ses (K-52) bölümlerinin kare/ses akışı dışında kapanması: oturum bitince
/// (<see cref="CloseSessionAsync"/>) ve birkaç saniyede bir temizlik turunda (<see cref="SweepAsync"/>). Görüntü
/// servisine bağlı değil; vision ayarlanmamış ortamda da teslim ve temizlik çalışıyor.
/// </summary>
/// <remarks>
/// Depolama (kanıt deposu ve şifreleyici) yalnızca yazılacak ya da sorulacak bir oturum varken çözümleniyor: şifreleme
/// anahtarı olmayan bir bilgisayarda teslim, kamera izlenmemiş oturumlar için eskisi gibi çalışsın (K-26).
///
/// Temizlik turu her oturumun bölümlerini kendi DI kapsamında (kendi DbContext'iyle) yazıyor: bir oturumun başarısız
/// yazımından change tracker'da kalan varlıklar sonraki oturumun SaveChanges'ına taşınmasın.
/// </remarks>
public sealed class CameraEpisodeCloser(
    CameraMonitorStore store,
    Func<ICameraMonitorStorage> storage,
    IServiceScopeFactory scopes,
    IOptions<CameraMonitorOptions> options,
    TimeProvider clock,
    ILogger<CameraEpisodeCloser> logger) : ISessionMonitoringCloser
{
    /// <summary>
    /// Teslim ve otomatik teslimde açık bölümleri son ölçümlerine göre yazar, durumu kapatır ve vektörü siler.
    /// Oturum satırı kilitliyken, işlem içinde ve durum değişmeden önce çağrılmalı (SessionService.CompleteAsync).
    /// </summary>
    public async Task CloseSessionAsync(Guid sessionId, CancellationToken ct = default)
    {
        if (!store.TryGet(sessionId, out var state))
        {
            return;
        }

        List<CameraEpisode> episodes;
        lock (state.Sync)
        {
            if (state.Closed)
            {
                return;
            }

            episodes = [.. state.Tracker.CloseAll(EpisodeEnd.SessionEnd), .. state.Speech.CloseAll(EpisodeEnd.SessionEnd)];
            if (state.Gap is { } gap)
            {
                episodes.Add(gap.CloseAtLastFailure(EpisodeEnd.SessionEnd));
                state.Gap = null;
            }

            // Ses boşlukları (K-52): servis yanıt vermiyordu ya da kareler gelirken ses gelmiyordu (S-24).
            if (state.AudioGap is { } audioGap)
            {
                episodes.Add(audioGap.CloseAtLastFailure(EpisodeEnd.SessionEnd));
                state.AudioGap = null;
            }

            if (state.AudioPresence.Close(EpisodeEnd.SessionEnd) is { } noAudio)
            {
                episodes.Add(noAudio);
            }

            // Kapalı işaretli durum temizlik turuna kadar kalıyor; yolda olan karenin sonucu atılıyor.
            state.Close();
        }

        // Çağıranın işleminde yazılıyor; oturum henüz kapanmadığı için olay servisi kabul ediyor.
        if (episodes.Count > 0)
        {
            await CameraEpisodeWriter.WriteAsync(store, storage(), logger, sessionId, episodes, ct);
        }
    }

    /// <summary>
    /// Temizlik turu: kapanmış ya da iptal edilmiş oturumların durumu olay yazılmadan silinir; kareleri kesilen
    /// oturumun açık bölümleri yazılır; uzun süredir kare gelmeyen oturumun durumu silinir.
    /// </summary>
    public async Task SweepAsync(CancellationToken ct = default)
    {
        var sessions = store.Snapshot();
        if (sessions.Count == 0)
        {
            return;
        }

        // İptal (biyometrik rıza geri alındı): olay yazılmıyor, durum vektörle birlikte siliniyor (K-45).
        // Salt okunur sorgu (AsNoTracking); turun kendi kapsamında.
        var ended = await storage().FindEndedAsync(sessions.Select(s => s.Key).ToList(), ct);
        foreach (var id in ended)
        {
            store.Remove(id);
        }

        var o = options.Value;
        var now = clock.GetUtcNow();
        foreach (var (id, state) in sessions)
        {
            if (ended.Contains(id))
            {
                continue;
            }

            var episodes = new List<CameraEpisode>();
            bool remove;
            lock (state.Sync)
            {
                if (!state.Closed)
                {
                    if (state.Tracker.IsStale(now))
                    {
                        episodes.AddRange(state.Tracker.CloseAll(EpisodeEnd.Stale));
                    }

                    if (state.Gap is { } gap && gap.IsStale(now, o.StaleAfter))
                    {
                        episodes.Add(gap.CloseAtLastFailure(EpisodeEnd.Stale));
                        state.Gap = null;
                    }

                    // Ses (K-52): parçalar ya da kareler kesilme süresi boyunca gelmediyse.
                    if (state.Speech.IsStale(now))
                    {
                        episodes.AddRange(state.Speech.CloseAll(EpisodeEnd.Stale));
                    }

                    if (state.AudioGap is { } audioGap && audioGap.IsStale(now, o.StaleAfter))
                    {
                        episodes.Add(audioGap.CloseAtLastFailure(EpisodeEnd.Stale));
                        state.AudioGap = null;
                    }

                    if (state.AudioPresence.CloseIfStale(now) is { } noAudio)
                    {
                        episodes.Add(noAudio);
                    }
                }

                remove = now - state.LastActivityAt >= o.IdleRemoveAfter
                    && (state.Closed || (!state.HasOpen && episodes.Count == 0));
                if (remove)
                {
                    // Kilit altında kapatılıyor: bu arada gelen kare durumu kapalı görüp sonucu atıyor.
                    state.Close();
                }
            }

            if (remove)
            {
                store.Remove(id, state);
                continue;
            }

            if (episodes.Count == 0)
            {
                continue;
            }

            try
            {
                // Oturum başına yeni kapsam (arka plan görevlerindeki kalıp): başarısız yazım kendi DbContext'iyle
                // birlikte atılıyor.
                await using var scope = scopes.CreateAsyncScope();
                var sessionStorage = scope.ServiceProvider.GetRequiredService<ICameraMonitorStorage>();
                await CameraEpisodeWriter.WriteAsync(store, sessionStorage, logger, id, episodes, ct);
            }
            catch (Exception) when (!ct.IsCancellationRequested)
            {
                // Tek oturumun yazma hatası (ör. veritabanı kısa süre erişilemez) turun geri kalanını durdurmasın.
                // Bölümler tracker'dan çıkmış durumda, geri konmuyor (K-45 Sınırlılıklar). Günlüğe yalnızca oturum.
                logger.LogWarning("Kamera bölümleri temizlik turunda yazılamadı: oturum {SessionId}", id);
            }
        }
    }
}
