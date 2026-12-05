using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;

namespace AIGuard.Api;

/// <summary>
/// Kestrel'in istek hatalarını (en sık: <c>[RequestSizeLimit]</c>'i aşan gövde) kendi durum koduyla döndürür (Y6).
/// </summary>
/// <remarks>
/// Gövde sınırı istekleri doğru reddediyordu, ama <see cref="BadHttpRequestException"/> ele alınmadığı için yanıt
/// 413 yerine 500 oluyor ve her istek günlüğe hata olarak düşüyordu. OWASP ZAP aktif taramasında "Buffer Overflow"
/// uyarısı bu yüzden çıktı (/api/agent/pair, /api/auth/logout). Gerçek bir taşma yok; istemci hatası istemci hatası
/// olarak dönsün ve günlük gereksiz hatayla dolmasın.
/// </remarks>
public sealed class BadRequestExceptionHandler(IProblemDetailsService problems, ILogger<BadRequestExceptionHandler> logger) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext context, Exception exception, CancellationToken ct)
    {
        if (exception is not BadHttpRequestException bad)
        {
            return false;
        }

        logger.LogInformation("Geçersiz istek ({Status}): {Path}", bad.StatusCode, context.Request.Path.Value);
        context.Response.StatusCode = bad.StatusCode;
        // İstemci JSON kabul etmiyorsa gövde yazılmayabilir; durum kodu yine korunsun (false dönülse varsayılan
        // işleyici 500'e çevirirdi).
        await problems.TryWriteAsync(new ProblemDetailsContext
        {
            HttpContext = context,
            ProblemDetails = new ProblemDetails
            {
                Status = bad.StatusCode,
                Title = bad.StatusCode == StatusCodes.Status413PayloadTooLarge ? "İstek gövdesi çok büyük." : "Geçersiz istek.",
            },
        });
        return true;
    }
}
