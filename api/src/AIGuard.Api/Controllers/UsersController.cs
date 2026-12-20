using AIGuard.Api.Auth;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Biometrics;
using AIGuard.Application.Users;
using AIGuard.Domain.Enums;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace AIGuard.Api.Controllers;

public sealed record CreatedUserResponse(Guid Id);

/// <summary>Adayın kayıt fotoğrafı (multipart).</summary>
public sealed class CandidatePhotoForm
{
    /// <summary>JPEG, PNG veya WebP, en fazla 5 MB.</summary>
    public IFormFile? Photo { get; init; }
}

/// <summary>
/// Yöneticinin kullanıcı yönetimi (E2, FR-01, FR-03). POST kartta var; GET ve PATCH FR-03 ve
/// E6'daki yönetici ekranı için eklendi (K-20).
/// </summary>
[ApiController]
[Route("api/users")]
[Authorize(Policy = AccessPolicies.Manage)]
public sealed class UsersController(UserService users, BiometricEnrollmentService enrollment) : ControllerBase
{
    // Fotoğraf + alan adı. Çok parçalı gövdenin diske tamponlanmaması için eşik dosya sınırının üzerinde:
    // ham fotoğraf geçici dosyaya da yazılmasın.
    private const int MaxPhotoBody = ImageFile.MaxPhotoBytes + 64 * 1024;

    /// <summary>Kullanıcıyı oluşturur ve e-postasına tek kullanımlık davet bağlantısı gönderir.</summary>
    [HttpPost]
    [RequestSizeLimit(4096)]
    [ProducesResponseType<CreatedUserResponse>(StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<IActionResult> Create(CreateUserRequest request, CancellationToken ct)
    {
        var result = await users.CreateAsync(User.GetUserId(), request, ct);
        return result.Status switch
        {
            UserOperationStatus.Success => StatusCode(StatusCodes.Status201Created, new CreatedUserResponse(result.Id!.Value)),
            UserOperationStatus.EmailTaken => Problem(statusCode: StatusCodes.Status409Conflict, title: "E-posta kullanımda.", detail: result.Error),
            _ => Problem(statusCode: StatusCodes.Status400BadRequest, title: "Geçersiz istek.", detail: result.Error),
        };
    }

    /// <param name="role">İsteğe bağlı rol süzgeci (ör. atama ekranında yalnızca adaylar).</param>
    [HttpGet]
    [ProducesResponseType<IReadOnlyList<UserSummary>>(StatusCodes.Status200OK)]
    public async Task<IReadOnlyList<UserSummary>> List([FromQuery] UserRole? role, CancellationToken ct) =>
        await users.ListAsync(role, ct);

    /// <summary>
    /// Daveti yeniden gönderir (K-49): yeni bağlantı, eskisi geçersiz. Kabul edilmiş davet ya da pasif kullanıcı
    /// 409; aynı kullanıcıya dakikada birden sık 429.
    /// </summary>
    [HttpPost("{id:guid}/invite")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    [ProducesResponseType(StatusCodes.Status429TooManyRequests)]
    public async Task<IActionResult> ResendInvite(Guid id, CancellationToken ct)
    {
        var result = await users.ResendInviteAsync(User.GetUserId(), id, ct);
        return result.Status switch
        {
            UserOperationStatus.Success => NoContent(),
            UserOperationStatus.NotFound => NotFound(),
            UserOperationStatus.TooSoon => Problem(statusCode: StatusCodes.Status429TooManyRequests, title: "İşlem yapılamıyor.", detail: result.Error),
            _ => Problem(statusCode: StatusCodes.Status409Conflict, title: "Çakışma.", detail: result.Error),
        };
    }

    /// <summary>Rol atama ve pasife alma/etkinleştirme; yalnızca gönderilen alanlar değişir.</summary>
    [HttpPatch("{id:guid}")]
    [RequestSizeLimit(1024)]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> Update(Guid id, UpdateUserRequest request, CancellationToken ct)
    {
        var result = await users.UpdateAsync(User.GetUserId(), id, request, ct);
        return result.Status switch
        {
            UserOperationStatus.Success => NoContent(),
            UserOperationStatus.NotFound => NotFound(),
            _ => Problem(statusCode: StatusCodes.Status400BadRequest, title: "Geçersiz istek.", detail: result.Error),
        };
    }

    /// <summary>
    /// Adayın kayıt fotoğrafını (vesikalık) yönetici yükler (A3, ekip kararı 30 Kasım). Fotoğraftan yalnızca şifreli yüz
    /// vektörü saklanır. Aday biyometrik açık rıza vermemişse 409 ve fotoğraf görüntü servisine gitmez (FR-04).
    /// Doğrulaması yapılmış ya da süren bir sınavı varken değiştirilemez (K-27).
    /// </summary>
    [HttpPost("{id:guid}/photo")]
    [Consumes("multipart/form-data")]
    [RequestSizeLimit(MaxPhotoBody)]
    [RequestFormLimits(MultipartBodyLengthLimit = MaxPhotoBody, MemoryBufferThreshold = MaxPhotoBody)]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    [ProducesResponseType(StatusCodes.Status422UnprocessableEntity)]
    [ProducesResponseType(StatusCodes.Status503ServiceUnavailable)]
    public async Task<IActionResult> UploadPhoto(Guid id, [FromForm] CandidatePhotoForm form, CancellationToken ct)
    {
        var photo = await FormFiles.ReadAsync(form.Photo, ImageFile.MaxPhotoBytes, ct);
        if (photo is null)
        {
            return Problem(statusCode: StatusCodes.Status400BadRequest, title: "Fotoğraf yok ya da 5 MB'tan büyük.");
        }

        EnrollResult result;
        try
        {
            result = await enrollment.EnrollAsync(User.GetUserId(), id, photo, ct);
        }
        catch (FaceServiceUnavailableException)
        {
            return Problem(statusCode: StatusCodes.Status503ServiceUnavailable, title: "Görüntü servisine şu an ulaşılamıyor; biraz sonra tekrar deneyin.");
        }

        return result.Status switch
        {
            EnrollStatus.Enrolled => NoContent(),
            EnrollStatus.NotCandidate => NotFound(),
            EnrollStatus.ConsentRequired => Problem(statusCode: 409, title: "Aday biyometrik açık rıza vermedi.",
                detail: "Aday hesabıyla girip Kayıt fotoğrafı sayfasından rıza vermeli; ardından fotoğraf yüklenebilir."),
            EnrollStatus.InvalidImage => Problem(statusCode: 400, title: "Fotoğraf JPEG, PNG veya WebP olmalı."),
            EnrollStatus.NoUsableFace => Problem(statusCode: 422, title: "Fotoğrafta tek ve net bir yüz bulunamadı.", detail: PhotoHint(result.FaceIssue)),
            _ => Problem(statusCode: 409, title: "Adayın süren bir sınav oturumu varken kayıt fotoğrafı değiştirilemez."),
        };
    }

    // Yöneticiye neyi düzeltmesi gerektiği söyleniyor (S2: her hatada neden ve çözüm). Bilinmeyen kodda genel öneri.
    private static string PhotoHint(string? issue) => issue switch
    {
        FaceIssue.NoFace => "Yüzün açıkça göründüğü bir fotoğraf seçin.",
        FaceIssue.MultipleFaces => "Fotoğrafta yalnızca aday olmalı; kırpma alanını adayın yüzüne göre ayarlayın.",
        FaceIssue.FaceTooSmall => "Yüz fotoğrafta çok küçük; kırpma alanını yüze yaklaştırın.",
        FaceIssue.ImageTooBlurry => "Fotoğraf bulanık; iyi ışıkta çekilmiş net bir fotoğraf seçin.",
        FaceIssue.InvalidImage => "Fotoğraf açılamadı; başka bir dosya deneyin.",
        _ => "Adayın yüzünün önden ve net göründüğü, yalnızca adayın olduğu bir fotoğraf seçin.",
    };
}
