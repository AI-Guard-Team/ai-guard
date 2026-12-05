using AIGuard.Application.Abstractions;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;

namespace AIGuard.Infrastructure.Email;

/// <summary>
/// Sahte e-posta gönderici (kart E2): e-posta göndermek yerine davet bağlantısını loga yazıyor.
/// <c>SMTP_HOST</c> tanımlı değilken kullanılıyor (geliştirme ve CI); gerçek gönderim <see cref="SmtpEmailSender"/> (K-49).
/// </summary>
/// <remarks>
/// Bağlantıdaki belirteç bir kimlik bilgisi: günlüğü okuyan biri başkasının şifresini belirleyebilir. Bu yüzden
/// bağlantı yalnızca Development'ta yazılıyor; başka ortamda SMTP ayarlanmamışsa yalnızca gönderilemediği yazılıyor
/// (Y6, OWASP A09).
/// </remarks>
public sealed class LoggingEmailSender(IConfiguration configuration, IHostEnvironment environment, ILogger<LoggingEmailSender> logger)
    : IEmailSender
{
    public Task SendInviteAsync(string email, string fullName, string inviteToken, DateTimeOffset expiresAt, CancellationToken ct = default)
    {
        if (!environment.IsDevelopment())
        {
            LogNotSent("Davet", email);
            return Task.CompletedTask;
        }

        // Önyüzdeki şifre belirleme sayfası (S1): /set-password?token=
        var link = EmailTemplates.Link(configuration, "set-password", inviteToken);

        logger.LogInformation(
            "[Sahte e-posta] Davet: {FullName} <{Email}> · bağlantı: {Link} · son geçerlilik: {ExpiresAt:u}",
            fullName, email, link, expiresAt);
        return Task.CompletedTask;
    }

    public Task SendPasswordResetAsync(string email, string fullName, string resetToken, DateTimeOffset expiresAt, CancellationToken ct = default)
    {
        if (!environment.IsDevelopment())
        {
            LogNotSent("Şifre sıfırlama", email);
            return Task.CompletedTask;
        }

        // Önyüzdeki şifre sıfırlama sayfası: /reset-password?token=
        var link = EmailTemplates.Link(configuration, "reset-password", resetToken);

        logger.LogInformation(
            "[Sahte e-posta] Şifre sıfırlama: {FullName} <{Email}> · bağlantı: {Link} · son geçerlilik: {ExpiresAt:u}",
            fullName, email, link, expiresAt);
        return Task.CompletedTask;
    }

    private void LogNotSent(string kind, string email) =>
        logger.LogWarning(
            "{Kind} e-postası {Email} adresine gönderilemedi: SMTP_HOST tanımlı değil. Bağlantı güvenlik nedeniyle loga yazılmadı.",
            kind, email);
}
