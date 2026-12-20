using AIGuard.Infrastructure.Email;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.FileProviders;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;

namespace AIGuard.IntegrationTests.Email;

/// <summary>SMTP ayarlı değilken davet ve sıfırlama belirteci yalnızca Development'ta loga yazılıyor (Y6, OWASP A09).</summary>
public class LoggingEmailSenderTests
{
    private const string Token = "gizli-belirtec-123";

    private sealed class Env(string name) : IHostEnvironment
    {
        public string EnvironmentName { get; set; } = name;
        public string ApplicationName { get; set; } = "AIGuard.Api";
        public string ContentRootPath { get; set; } = AppContext.BaseDirectory;
        public IFileProvider ContentRootFileProvider { get; set; } = new NullFileProvider();
    }

    private sealed class CapturingLogger : ILogger<LoggingEmailSender>
    {
        public List<string> Lines { get; } = [];
        public IDisposable? BeginScope<TState>(TState state) where TState : notnull => null;
        public bool IsEnabled(LogLevel logLevel) => true;

        public void Log<TState>(LogLevel logLevel, EventId eventId, TState state, Exception? exception, Func<TState, Exception?, string> formatter) =>
            Lines.Add(formatter(state, exception));
    }

    private static (LoggingEmailSender Sender, CapturingLogger Log) Create(string environment)
    {
        var configuration = new ConfigurationBuilder().AddInMemoryCollection(new Dictionary<string, string?> { ["Web:BaseUrl"] = "https://aiguard.test" }).Build();
        var log = new CapturingLogger();
        return (new LoggingEmailSender(configuration, new Env(environment), log), log);
    }

    [Theory]
    [InlineData("Production")]
    [InlineData("Staging")]
    public async Task Outside_development_the_link_and_token_are_not_logged(string environment)
    {
        var (sender, log) = Create(environment);

        await sender.SendInviteAsync("aday@aiguard.test", "Aday", Token, DateTimeOffset.UnixEpoch);
        await sender.SendPasswordResetAsync("aday@aiguard.test", "Aday", Token, DateTimeOffset.UnixEpoch);

        Assert.Equal(2, log.Lines.Count);
        Assert.All(log.Lines, line =>
        {
            Assert.DoesNotContain(Token, line);
            Assert.Contains("SMTP_HOST tanımlı değil", line);
        });
    }

    [Fact]
    public async Task In_development_the_link_is_logged_for_local_testing()
    {
        var (sender, log) = Create("Development");

        await sender.SendInviteAsync("aday@aiguard.test", "Aday", Token, DateTimeOffset.UnixEpoch);

        Assert.Contains(Token, Assert.Single(log.Lines));
    }
}
