namespace AIGuard.Application.Abstractions;

/// <summary>Bir ses parçasının ölçümü (docs/contracts.md 6. bölüm). Eşik vision'da; <see cref="Speech"/> onun kararı.</summary>
/// <param name="Speech"><c>prob ≥ vad_threshold</c>.</param>
/// <param name="Prob">En az 0,25 sn kesintisiz korunan en yüksek konuşma olasılığı (0–1).</param>
/// <param name="SpeechSec">Konuşma bölümlerinin toplam süresi; <see cref="DurationSec"/>'i aşmaz.</param>
/// <param name="DurationSec">Parçanın 16 kHz'e dönüştürülmüş süresi (0–10 sn).</param>
public sealed record AudioMeasurement(bool Speech, double Prob, double SpeechSec, double DurationSec);

public enum AudioAnalysisStatus
{
    /// <summary>Ölçüm geldi.</summary>
    Ok,

    /// <summary>422 INVALID_AUDIO: adayın parçası çözülemedi. Boşluk sayılmıyor, parça atlanıyor.</summary>
    InvalidAudio,

    /// <summary>Servis ya da sözleşme sorunu: ulaşılamadı, zaman aşımı, 401, 503, VALIDATION_ERROR, eksik alan.</summary>
    Unavailable,
}

/// <param name="HttpStatus">Servis yanıt verdiyse HTTP durumu; ulaşılamadıysa <c>null</c>.</param>
/// <param name="Code">Hata kodu: servisin <c>error.code</c>'u ya da istemcinin koyduğu (UNREACHABLE, TIMEOUT, INVALID_RESPONSE …).</param>
public sealed record AudioAnalysisResult(
    AudioAnalysisStatus Status, AudioMeasurement? Measurement = null, int? HttpStatus = null, string? Code = null)
{
    /// <summary>Vision'ın çözülemeyen ses için döndürdüğü kod (docs/contracts.md 1. bölüm).</summary>
    public const string InvalidAudioCode = "INVALID_AUDIO";

    public static AudioAnalysisResult Ok(AudioMeasurement measurement) => new(AudioAnalysisStatus.Ok, measurement);

    public static AudioAnalysisResult InvalidAudio() => new(AudioAnalysisStatus.InvalidAudio, HttpStatus: 422, Code: InvalidAudioCode);

    public static AudioAnalysisResult Unavailable(int? httpStatus, string? code) => new(AudioAnalysisStatus.Unavailable, null, httpStatus, code);
}

/// <summary>Görüntü servisinin <c>/internal/analyze/audio</c> ucu (D5). Durumsuz; SPEECH kuralı API'de (S-20, K-52).</summary>
/// <remarks>
/// Servis sorunları istisna değil <see cref="AudioAnalysisStatus.Unavailable"/> olarak dönüyor; yalnızca
/// <paramref name="ct"/> iptal edilirse <see cref="OperationCanceledException"/>.
/// </remarks>
public interface IAudioAnalysisService
{
    Task<AudioAnalysisResult> AnalyzeAsync(Guid sessionId, byte[] chunk, AudioFormat format, DateTimeOffset ts, CancellationToken ct = default);
}
