using System.Globalization;
using System.Threading.RateLimiting;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.RateLimiting;

namespace AIGuard.Api;

/// <summary>Girişsiz kimlik doğrulama uçları için IP başına hız sınırı (Y6, OWASP A04/A07).</summary>
/// <remarks>
/// <para>Hesap kilidi (5 hatalı deneme, 15 dk) tek hesaba karşı denemeyi durduruyor ama aynı şifreyi çok sayıda
/// hesapta denemeyi (password spraying) ve bir adayın hesabını bilerek kilitletmeyi durdurmuyor. Bu sınır
/// IP başına istek sayısını kısıtlıyor.</para>
/// <para>Sınav salonunda adaylar aynı dış IP'den gelebilir; sınır bu yüzden ayarlanabilir ve varsayılanı geniş
/// (dakikada 30, ani 30). IP, güvenilen vekilden gelen X-Forwarded-For'dan (K-16); bu yüzden
/// <c>UseForwardedHeaders</c>'tan sonra çalışmalı. Ajanın sinyal ucu sınırlanmıyor: HMAC'li ve her aday 5 sn'de bir gönderiyor.</para>
/// </remarks>
public static class RateLimitingSetup
{
    /// <summary>Giriş, yenileme, davet ve sıfırlama uçları.</summary>
    public const string Auth = "auth";

    /// <summary>E-posta gönderen uç (şifremi unuttum): daha sıkı.</summary>
    public const string AuthEmail = "auth-email";

    public const string SectionName = "RateLimiting";

    public sealed class Options
    {
        /// <summary>Kapalıysa (entegrasyon testleri) hiçbir istek sınırlanmıyor.</summary>
        public bool Enabled { get; set; } = true;

        public int AuthPerMinute { get; set; } = 30;

        public int AuthEmailPerMinute { get; set; } = 5;
    }

    public static IServiceCollection AddAuthRateLimiting(this IServiceCollection services, IConfiguration configuration)
    {
        var options = configuration.GetSection(SectionName).Get<Options>() ?? new Options();
        if (options.AuthPerMinute < 1 || options.AuthEmailPerMinute < 1)
        {
            throw new InvalidOperationException($"{SectionName}: dakikadaki istek sayıları en az 1 olmalı.");
        }

        services.AddRateLimiter(limiter =>
        {
            limiter.AddPolicy(Auth, context => Partition(context, options.Enabled, options.AuthPerMinute));
            limiter.AddPolicy(AuthEmail, context => Partition(context, options.Enabled, options.AuthEmailPerMinute));
            limiter.OnRejected = async (context, ct) =>
            {
                var http = context.HttpContext;
                if (context.Lease.TryGetMetadata(MetadataName.RetryAfter, out var retryAfter))
                {
                    http.Response.Headers.RetryAfter = ((int)Math.Ceiling(retryAfter.TotalSeconds)).ToString(CultureInfo.InvariantCulture);
                }

                http.RequestServices.GetRequiredService<ILoggerFactory>().CreateLogger(typeof(RateLimitingSetup))
                    .LogWarning("Hız sınırı aşıldı: {Path} {Ip}", http.Request.Path.Value, http.Connection.RemoteIpAddress);

                http.Response.StatusCode = StatusCodes.Status429TooManyRequests;
                await http.RequestServices.GetRequiredService<IProblemDetailsService>().WriteAsync(new ProblemDetailsContext
                {
                    HttpContext = http,
                    ProblemDetails = new ProblemDetails
                    {
                        Status = StatusCodes.Status429TooManyRequests,
                        Title = "Çok fazla deneme yapıldı.",
                        Detail = "Bir dakika bekleyip yeniden deneyin.",
                    },
                });
            };
        });

        return services;
    }

    private static RateLimitPartition<string> Partition(HttpContext context, bool enabled, int perMinute)
    {
        if (!enabled)
        {
            return RateLimitPartition.GetNoLimiter("off");
        }

        var ip = context.Connection.RemoteIpAddress?.ToString() ?? "unknown";
        return RateLimitPartition.GetTokenBucketLimiter(ip, _ => new TokenBucketRateLimiterOptions
        {
            TokenLimit = perMinute,
            TokensPerPeriod = perMinute,
            ReplenishmentPeriod = TimeSpan.FromMinutes(1),
            QueueLimit = 0,
            AutoReplenishment = true,
        });
    }
}
