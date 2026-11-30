using AIGuard.Domain.Enums;

namespace AIGuard.Application.Users;

public sealed record CreateUserRequest(string? FullName, string? Email, UserRole? Role);

/// <summary>Yalnızca gönderilen alanlar değişiyor (FR-03: rol atama, pasife alma).</summary>
public sealed record UpdateUserRequest(UserRole? Role, bool? IsActive);

public enum InviteStatus
{
    /// <summary>Davet gönderildi, şifre henüz belirlenmedi.</summary>
    Pending,

    /// <summary>Davetin süresi doldu; şifre belirlenmedi.</summary>
    Expired,

    Accepted,
}

/// <summary>Yönetici kullanıcı listesindeki satır. Şifre özeti ve belirteçler hiçbir zaman dönmüyor.</summary>
/// <param name="BiometricConsent">Aday geri alınmamış biyometrik açık rıza vermiş; fotoğraf ancak bu durumda yüklenebilir.</param>
/// <param name="PhotoEnrolledAt">Kayıt fotoğrafının (yüz şablonunun) yüklendiği an; yoksa null.</param>
public sealed record UserSummary(
    Guid Id,
    string FullName,
    string Email,
    UserRole Role,
    bool IsActive,
    InviteStatus InviteStatus,
    DateTimeOffset CreatedAt,
    DateTimeOffset? LastLoginAt = null,
    bool BiometricConsent = false,
    DateTimeOffset? PhotoEnrolledAt = null);

public enum UserOperationStatus
{
    Success,
    NotFound,
    Invalid,

    /// <summary>Bu e-postayla bir hesap zaten var.</summary>
    EmailTaken,

    /// <summary>Davet kabul edilmiş ya da kullanıcı pasif; davet yeniden gönderilemez.</summary>
    Conflict,

    /// <summary>Davet az önce gönderildi (bekleme süresi).</summary>
    TooSoon,
}

public sealed record UserOperationResult(UserOperationStatus Status, string? Error = null, Guid? Id = null);
