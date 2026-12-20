using System.Globalization;
using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Monitoring;
using Microsoft.Extensions.Configuration;

namespace AIGuard.Infrastructure.Vision;

/// <summary>Görüntü servisinin ses analizi ucuna HTTP istemcisi (docs/contracts.md 6. bölüm, D5).</summary>
/// <remarks>
/// POST /internal/analyze/audio { sessionId, chunk, format, ts }
///   → { sessionId, ts, speech, prob, speechSec, durationSec, processingMs }
///
/// Yanıtlar kare istemcisindeki (VisionFrameAnalysisService) gibi ikiye ayrılıyor:
/// - Adayın parçası: 422 INVALID_AUDIO → <see cref="AudioAnalysisStatus.InvalidAudio"/> (parça atlanıyor).
/// - Servis ya da sözleşme sorunu: bağlantı hatası, zaman aşımı, 401, 503, VALIDATION_ERROR, bilinmeyen kod, eksik
///   ya da aralık dışı alan → <see cref="AudioAnalysisStatus.Unavailable"/> (ses kaynaklı MONITORING_GAP).
/// Günlüğü çağıran yazıyor, boşluk başına bir kez (CameraMonitor); burada ses ve olasılık hiç yazılmıyor (K-27).
/// </remarks>
public sealed class VisionAudioAnalysisService(HttpClient http) : IAudioAnalysisService
{
    private const string AudioPath = "internal/analyze/audio";
    private const string KeyHeader = "X-Service-Key";

    /// <summary>Vision 10 sn'den uzun sesi reddediyor (INVALID_AUDIO); daha uzun süre sözleşmeye aykırı.</summary>
    public const double MaxChunkSeconds = 10;

    /// <summary>
    /// Adres ve anahtar VisionFaceService ile aynı ayarlardan, zaman aşımı kare istemcisiyle aynı. Anahtar yoksa
    /// istek gönderilmiyor (ses anahtarsız gitmesin), sonuç NOT_CONFIGURED boşluğu; ses ucu 500 vermiyor.
    /// </summary>
    public static void Configure(HttpClient client, IConfiguration configuration, CameraMonitorOptions options)
    {
        var url = configuration[VisionFaceService.UrlSetting];
        client.BaseAddress = new Uri((string.IsNullOrWhiteSpace(url) ? VisionFaceService.DefaultUrl : url).TrimEnd('/') + "/");

        var key = configuration[VisionFaceService.KeySetting];
        if (!string.IsNullOrWhiteSpace(key))
        {
            client.DefaultRequestHeaders.Add(KeyHeader, key);
        }

        client.Timeout = TimeSpan.FromSeconds(options.VisionTimeoutSeconds);
    }

    public async Task<AudioAnalysisResult> AnalyzeAsync(
        Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset ts, CancellationToken ct = default)
    {
        if (!http.DefaultRequestHeaders.Contains(KeyHeader))
        {
            return AudioAnalysisResult.Unavailable(null, "NOT_CONFIGURED");
        }

        var request = new Dictionary<string, object?>
        {
            ["sessionId"] = sessionId,
            ["chunk"] = Convert.ToBase64String(chunk),
            ["format"] = format == AudioFormat.Wav ? "wav" : "webm",
            // Kültürden bağımsız (kare istemcisiyle aynı).
            ["ts"] = ts.UtcDateTime.ToString("yyyy-MM-ddTHH:mm:ss.fffZ", CultureInfo.InvariantCulture),
        };

        HttpResponseMessage response;
        try
        {
            response = await http.PostAsJsonAsync(AudioPath, request, ct);
        }
        catch (TaskCanceledException) when (!ct.IsCancellationRequested)
        {
            return AudioAnalysisResult.Unavailable(null, "TIMEOUT");
        }
        catch (HttpRequestException)
        {
            return AudioAnalysisResult.Unavailable(null, "UNREACHABLE");
        }

        using (response)
        {
            var status = (int)response.StatusCode;
            if (response.StatusCode == HttpStatusCode.UnprocessableEntity)
            {
                var code = await ReadErrorCodeAsync(response, ct);
                return code == AudioAnalysisResult.InvalidAudioCode
                    ? AudioAnalysisResult.InvalidAudio()
                    : AudioAnalysisResult.Unavailable(status, code);
            }

            if (!response.IsSuccessStatusCode)
            {
                // 401: anahtar uyuşmuyor; 503 MODELS_NOT_READY: modeller yükleniyor.
                return AudioAnalysisResult.Unavailable(status, await ReadErrorCodeAsync(response, ct));
            }

            AudioResponse? body;
            try
            {
                body = await response.Content.ReadFromJsonAsync<AudioResponse>(ct);
            }
            catch (Exception ex) when (ex is JsonException or NotSupportedException)
            {
                return AudioAnalysisResult.Unavailable(status, "UNREADABLE_RESPONSE");
            }
            catch (InvalidOperationException)
            {
                // Gövde okunamadı (ör. geçersiz charset); ses isteği 500 almasın, boşluk sayılsın.
                return AudioAnalysisResult.Unavailable(status, "INVALID_RESPONSE");
            }

            var measurement = body is null ? null : ToMeasurement(body, sessionId);
            return measurement is null
                ? AudioAnalysisResult.Unavailable(status, "INVALID_RESPONSE")
                : AudioAnalysisResult.Ok(measurement);
        }
    }

    /// <summary>Yanıtı sözleşmeye göre doğrular; uymuyorsa <c>null</c> (sözleşme kayması, boşluk sayılıyor).</summary>
    private static AudioMeasurement? ToMeasurement(AudioResponse b, Guid sessionId)
    {
        if (b.SessionId != sessionId
            || b.Speech is not { } speech
            || b.Prob is not { } prob || !double.IsFinite(prob) || prob is < 0 or > 1
            || b.DurationSec is not { } duration || !double.IsFinite(duration) || duration is <= 0 or > MaxChunkSeconds
            || b.SpeechSec is not { } speechSec || !double.IsFinite(speechSec) || speechSec < 0 || speechSec > duration
            || (!speech && speechSec != 0))
        {
            return null;
        }

        return new AudioMeasurement(speech, prob, speechSec, duration);
    }

    private static async Task<string?> ReadErrorCodeAsync(HttpResponseMessage response, CancellationToken ct)
    {
        try
        {
            var body = await response.Content.ReadFromJsonAsync<ErrorResponse>(ct);
            return body?.Error?.Code;
        }
        catch (Exception ex) when (ex is JsonException or NotSupportedException or InvalidOperationException)
        {
            // Sözleşme dışı gövde (ör. FastAPI'nin varsayılan hata biçimi); kod yok sayılıyor.
            return null;
        }
    }

    private sealed record AudioResponse(Guid? SessionId, bool? Speech, double? Prob, double? SpeechSec, double? DurationSec);

    private sealed record ErrorResponse(ErrorDetail? Error);

    private sealed record ErrorDetail(string? Code, string? Message);
}
