using System.Collections.Concurrent;
using AIGuard.Application.Audit;
using AIGuard.Infrastructure.Security;
using Microsoft.AspNetCore.Routing;

namespace AIGuard.Api.Audit;

/// <summary>
/// Yanıt 401 ya da 403 ise reddi denetim kaydına yazdırır (GAB 3.3.2, S-27). Yetkilendirmeyi sardığı için hem rol
/// kuralının hem de denetleyicinin döndürdüğü reddi görüyor. Kayıt yazılamazsa istek etkilenmiyor; yalnızca günlüğe
/// yazılıyor.
/// </summary>
/// <remarks>
/// Girişsiz ret (kullanıcısı olmayan 401) aynı IP ve aynı uç için dakikada en fazla bir kez yazılıyor; aradaki retler
/// bir sonraki kayda <c>suppressed</c> sayısı olarak giriyor. Denetim kaydı 1 yıl silinemediği için, kimlik bilgisi
/// olmayan biri ardı ardına istekle tabloyu şişiremesin. Giriş yapmış kullanıcının retleri tek tek yazılıyor: kim
/// olduğu belli. Yol, uç şablonu değil gerçek istek yolu olduğu için uzunluğu sınırlanıyor.
/// </remarks>
public sealed class AccessDeniedAuditMiddleware(RequestDelegate next, TimeProvider clock, ILogger<AccessDeniedAuditMiddleware> logger)
{
    public static readonly TimeSpan AnonymousWindow = TimeSpan.FromMinutes(1);

    public const int MaxPathLength = 300;

    // Bellek sınırsız büyümesin; dolunca eski pencereler atılıyor (en kötü durumda bir ret fazladan yazılır).
    private const int MaxTrackedKeys = 10_000;

    private readonly ConcurrentDictionary<string, AnonymousWindowState> _anonymous = new();

    public async Task InvokeAsync(HttpContext context, AccessDeniedRecorder recorder)
    {
        await next(context);

        var status = context.Response.StatusCode;
        if (status is not (StatusCodes.Status401Unauthorized or StatusCodes.Status403Forbidden))
        {
            return;
        }

        // Kullanıcı yalnızca belirteci doğrulanmışsa yazılıyor; 401'de doğrulanmamış bir belirtecin içeriğine güvenilmiyor.
        Guid? userId = context.User.Identity?.IsAuthenticated == true
            && Guid.TryParse(context.User.FindFirst(JwtClaimNames.Subject)?.Value, out var id) ? id : null;
        var path = context.Request.Path.Value ?? string.Empty;
        var route = (context.GetEndpoint() as RouteEndpoint)?.RoutePattern.RawText ?? path;
        if (path.Length > MaxPathLength)
        {
            path = path[..MaxPathLength];
        }

        if (route.Length > MaxPathLength)
        {
            route = route[..MaxPathLength];
        }

        var suppressed = 0;
        if (userId is null && !ShouldRecordAnonymous($"{context.Connection.RemoteIpAddress}|{context.Request.Method}|{route}", out suppressed))
        {
            return;
        }

        try
        {
            // İstek iptal edilse de kayıt yazılsın: istemcinin bağlantıyı kesmesi reddi kayıttan düşürmemeli.
            await recorder.RecordAsync(userId, status, context.Request.Method, route, path, suppressed, CancellationToken.None);
        }
        catch (Exception ex)
        {
            logger.LogWarning(ex, "Reddedilen istek denetim kaydına yazılamadı: {Status} {Method} {Path}", status, context.Request.Method, path);
        }
    }

    /// <summary>Penceredeki ilk ret yazılıyor; sonrakiler sayılıp bir sonraki pencerenin kaydına ekleniyor.</summary>
    private bool ShouldRecordAnonymous(string key, out int suppressed)
    {
        var now = clock.GetUtcNow();
        if (_anonymous.Count > MaxTrackedKeys)
        {
            foreach (var old in _anonymous.Where(e => now - e.Value.WindowStart >= AnonymousWindow).Select(e => e.Key).ToList())
            {
                _anonymous.TryRemove(old, out _);
            }
        }

        var state = _anonymous.GetOrAdd(key, _ => new AnonymousWindowState());
        lock (state)
        {
            if (state.Recorded && now - state.WindowStart < AnonymousWindow)
            {
                state.Suppressed++;
                suppressed = 0;
                return false;
            }

            suppressed = state.Suppressed;
            state.Recorded = true;
            state.WindowStart = now;
            state.Suppressed = 0;
            return true;
        }
    }

    private sealed class AnonymousWindowState
    {
        public bool Recorded { get; set; }

        public DateTimeOffset WindowStart { get; set; }

        public int Suppressed { get; set; }
    }
}
