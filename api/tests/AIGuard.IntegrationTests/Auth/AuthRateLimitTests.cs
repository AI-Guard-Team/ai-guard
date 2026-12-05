using System.Net;
using System.Net.Http.Json;
using Microsoft.AspNetCore.Mvc;

namespace AIGuard.IntegrationTests.Auth;

/// <summary>Girişsiz kimlik doğrulama uçlarında IP başına hız sınırı (Y6, OWASP A04/A07).</summary>
public class AuthRateLimitTests(PostgresFixture fx) : IClassFixture<PostgresFixture>
{
    private TestApi Limited(int perMinute = 3, int emailPerMinute = 2) => new(fx, settings: new Dictionary<string, string>
    {
        ["RateLimiting:Enabled"] = "true",
        ["RateLimiting:AuthPerMinute"] = perMinute.ToString(),
        ["RateLimiting:AuthEmailPerMinute"] = emailPerMinute.ToString(),
    });

    [SkippableFact]
    public async Task Login_attempts_over_the_limit_get_429_with_retry_after_even_for_different_accounts()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var client = Limited().Anonymous();

        // Farklı hesaplar: hesap kilidi bunu durdurmuyor (password spraying); IP sınırı durduruyor.
        for (var i = 0; i < 3; i++)
        {
            var allowed = await client.PostAsJsonAsync("/api/auth/login", new { email = $"yok{i}@aiguard.test", password = "yanlis-sifre-123" });
            Assert.Equal(HttpStatusCode.Unauthorized, allowed.StatusCode);
        }

        var limited = await client.PostAsJsonAsync("/api/auth/login", new { email = "yok9@aiguard.test", password = "yanlis-sifre-123" });

        Assert.Equal(HttpStatusCode.TooManyRequests, limited.StatusCode);
        Assert.True(limited.Headers.RetryAfter is not null || limited.Headers.Contains("Retry-After"));
        var problem = await limited.Content.ReadFromJsonAsync<ProblemDetails>();
        Assert.Equal("Çok fazla deneme yapıldı.", problem!.Title);
    }

    [SkippableFact]
    public async Task Forgot_password_has_its_own_tighter_limit()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var client = Limited(perMinute: 10, emailPerMinute: 2).Anonymous();

        for (var i = 0; i < 2; i++)
        {
            var allowed = await client.PostAsJsonAsync("/api/auth/forgot-password", new { email = $"kimse{i}@aiguard.test" });
            Assert.True(allowed.IsSuccessStatusCode, allowed.StatusCode.ToString());
        }

        var limited = await client.PostAsJsonAsync("/api/auth/forgot-password", new { email = "kimse3@aiguard.test" });
        Assert.Equal(HttpStatusCode.TooManyRequests, limited.StatusCode);

        // Giriş ucu ayrı kovada: e-posta sınırı dolunca giriş denemesi hâlâ işleniyor.
        var login = await client.PostAsJsonAsync("/api/auth/login", new { email = "kimse@aiguard.test", password = "yanlis-sifre-123" });
        Assert.Equal(HttpStatusCode.Unauthorized, login.StatusCode);
    }

    [SkippableFact]
    public async Task Limit_is_english_when_the_interface_is_english()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");
        var client = Limited(perMinute: 1).Anonymous();
        client.DefaultRequestHeaders.AcceptLanguage.ParseAdd("en");

        await client.PostAsJsonAsync("/api/auth/login", new { email = "a@aiguard.test", password = "yanlis-sifre-123" });
        var limited = await client.PostAsJsonAsync("/api/auth/login", new { email = "b@aiguard.test", password = "yanlis-sifre-123" });

        Assert.Equal(HttpStatusCode.TooManyRequests, limited.StatusCode);
        Assert.Equal("Too many attempts.", (await limited.Content.ReadFromJsonAsync<ProblemDetails>())!.Title);
    }
}
