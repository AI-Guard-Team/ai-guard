using System.Net;
using System.Net.Http.Json;
using AIGuard.Api;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.Logging.Abstractions;

namespace AIGuard.IntegrationTests;

/// <summary>Y6 güvenlik taramasında (OWASP ZAP) çıkan bulguların düzeltmeleri.</summary>
public class SecurityHardeningTests(PostgresFixture fx) : IClassFixture<PostgresFixture>
{
    private TestApi? _api;
    private TestApi Api => _api ??= new TestApi(fx);

    [Theory]
    [InlineData(StatusCodes.Status413PayloadTooLarge, "İstek gövdesi çok büyük.")]
    [InlineData(StatusCodes.Status400BadRequest, "Geçersiz istek.")]
    public async Task Kestrel_request_errors_keep_their_status_instead_of_500(int status, string title)
    {
        // [RequestSizeLimit]'i aşan gövde Kestrel'de BadHttpRequestException; TestServer gövde sınırını uygulamadığı
        // için işleyici doğrudan sınanıyor. Gerçek Kestrel'deki 413 Y6 raporunda curl ile doğrulandı.
        var problems = new CapturingProblems();
        var handler = new BadRequestExceptionHandler(problems, NullLogger<BadRequestExceptionHandler>.Instance);
        var context = new DefaultHttpContext();

        var handled = await handler.TryHandleAsync(context, new BadHttpRequestException("çok büyük", status), CancellationToken.None);

        Assert.True(handled);
        Assert.Equal(status, context.Response.StatusCode);
        Assert.Equal(title, problems.Last!.ProblemDetails.Title);
    }

    [Fact]
    public async Task Other_exceptions_are_left_to_the_default_handler()
    {
        var handler = new BadRequestExceptionHandler(new CapturingProblems(), NullLogger<BadRequestExceptionHandler>.Instance);

        Assert.False(await handler.TryHandleAsync(new DefaultHttpContext(), new InvalidOperationException(), CancellationToken.None));
    }

    private sealed class CapturingProblems : IProblemDetailsService
    {
        public ProblemDetailsContext? Last { get; private set; }

        public ValueTask WriteAsync(ProblemDetailsContext context)
        {
            Last = context;
            return ValueTask.CompletedTask;
        }
    }

    [SkippableFact]
    public async Task Api_responses_carry_nosniff_and_same_origin_resource_policy()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");

        var response = await Api.Anonymous().GetAsync("/api/exams");

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
        Assert.Equal("nosniff", response.Headers.GetValues("X-Content-Type-Options").Single());
        Assert.Equal("same-origin", response.Headers.GetValues("Cross-Origin-Resource-Policy").Single());
    }
}
