using AIGuard.Api.Auth;
using AIGuard.Application.Biometrics;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace AIGuard.Api.Controllers;

/// <param name="TextVersion">Adaya gösterilen biyometrik rıza metninin sürümü.</param>
public sealed record BiometricConsentRequest(string? TextVersion);

/// <summary>
/// Adayın biyometrik rızası ve kayıt fotoğrafı durumu (A3). Fotoğrafı aday değil yönetici yüklüyor
/// (<c>POST /api/users/{id}/photo</c>); aday yalnızca açık rızasını veriyor ya da geri alıyor.
/// </summary>
[ApiController]
[Route("api/me")]
// Kart: yalnızca Candidate ve yalnızca kendi kaydı; kimlik JWT'den geliyor, istekte kullanıcı kimliği yok.
[Authorize(Policy = AccessPolicies.TakeExam)]
public sealed class BiometricsController(BiometricEnrollmentService enrollment) : ControllerBase
{
    /// <summary>
    /// Kartta yok; "Sınavlarım" ve kayıt fotoğrafı ekranları için (UI1). Adayın yüz şablonu var mı,
    /// ne zaman oluşturuldu, hangi rıza metniyle. Vektör dönmüyor.
    /// </summary>
    [HttpGet("biometric")]
    [ProducesResponseType<BiometricStatus>(StatusCodes.Status200OK)]
    public async Task<BiometricStatus> GetBiometricStatus(CancellationToken ct)
    {
        Response.Headers.CacheControl = "no-store";
        return await enrollment.GetStatusAsync(User.GetUserId(), ct);
    }

    /// <summary>
    /// Biyometrik açık rıza (FR-04). Yönetici kayıt fotoğrafını ancak bu rızadan sonra yükleyebilir. Aynı metne
    /// ikinci kez rıza zararsız.
    /// </summary>
    [HttpPost("biometric-consent")]
    [RequestSizeLimit(1024)]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status403Forbidden)]
    public async Task<IActionResult> GrantConsent(BiometricConsentRequest request, CancellationToken ct)
    {
        var result = await enrollment.GrantConsentAsync(User.GetUserId(), request.TextVersion, ct);
        return result switch
        {
            ConsentGrantStatus.Granted => NoContent(),
            ConsentGrantStatus.VersionMismatch => Problem(statusCode: 400, title: "Rıza metni güncel değil; sayfayı yenileyip tekrar onaylayın."),
            _ => Problem(statusCode: 403, title: "Biyometrik rızayı yalnızca adaylar verebilir."),
        };
    }

    /// <summary>Biyometrik rızayı geri alır; yüz vektörü silinir, açık oturumlar iptal edilir (FR-05).</summary>
    [HttpDelete("biometric-consent")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    public async Task<IActionResult> WithdrawConsent(CancellationToken ct)
    {
        var userId = User.GetUserId();

        var result = await enrollment.WithdrawConsentAsync(userId, ct);
        return result.UserFound ? NoContent() : Unauthorized();
    }
}
