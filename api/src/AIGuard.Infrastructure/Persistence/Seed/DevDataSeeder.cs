using AIGuard.Application.Abstractions;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;

namespace AIGuard.Infrastructure.Persistence.Seed;

/// <summary>
/// Geliştirme ortamı için örnek veri: 1 yönetici, 1 değerlendirici, 2 aday ve 1 sınav.
/// Göçe konmadı, yalnızca Development'ta açılışta yükleniyor (K-06). Veritabanında
/// kullanıcı varsa hiçbir şey yapmıyor.
/// </summary>
/// <remarks>
/// Şifre Seed:DefaultPassword ayarından okunuyor; ayar yoksa kullanıcılar şifresiz oluşuyor
/// ve giriş yapılamıyor.
/// </remarks>
public sealed class DevDataSeeder(
    AppDbContext db,
    IPasswordHasher passwordHasher,
    IHostEnvironment environment,
    IConfiguration configuration,
    ILogger<DevDataSeeder> logger)
{
    public const int MinimumSeedPasswordLength = 12;

    /// <summary>aday1 ve aday2 dışında eklenen deneme adayı sayısı (aday3…aday12).</summary>
    public const int ExtraCandidates = 10;

    /// <summary>Deney 3 (A6) için açılabilecek en fazla sanal aday; kartta en büyük koşul 50 aday.</summary>
    public const int MaxLoadTestCandidates = 100;

    /// <summary>Deney 3 sanal adayının e-postası: <c>deney01@aiguard.local</c> …</summary>
    public static string LoadTestEmail(int index) => $"deney{index:00}@aiguard.local";

    public async Task SeedAsync(CancellationToken cancellationToken = default)
    {
        // Program.cs zaten kontrol ediyor; yanlışlıkla başka yerden çağrılırsa diye burada da.
        if (!environment.IsDevelopment())
        {
            logger.LogWarning("DevDataSeeder yalnızca Development ortamında çalışır; atlandı.");
            return;
        }

        // Göçler uygulanmamışsa anlaşılır bir uyarı verip çıkıyoruz.
        if ((await db.Database.GetPendingMigrationsAsync(cancellationToken)).Any())
        {
            logger.LogWarning("Uygulanmamış göçler var; örnek veri yüklenmedi. Önce 'dotnet ef database update' çalıştırın.");
            return;
        }

        var password = configuration["Seed:DefaultPassword"];
        if (password is not null && password.Length < MinimumSeedPasswordLength)
        {
            throw new InvalidOperationException(
                $"Seed:DefaultPassword en az {MinimumSeedPasswordLength} karakter olmalı.");
        }

        if (!await db.Users.AnyAsync(cancellationToken))
        {
            await SeedSampleDataAsync(password, cancellationToken);
        }

        // Örnek veri yüklü olsa da çalışıyor: deney ortamı mevcut bir geliştirme veritabanında kurulabilsin.
        await SeedLoadTestCandidatesAsync(password, cancellationToken);
    }

    private async Task SeedSampleDataAsync(string? password, CancellationToken cancellationToken)
    {
        var now = DateTimeOffset.UtcNow;

        User CreateUser(string name, string email, UserRole role)
        {
            var user = new User
            {
                FullName = name,
                Email = email,
                NormalizedEmail = User.NormalizeEmail(email),
                Role = role,
            };
            if (password is not null)
            {
                user.PasswordHash = passwordHasher.Hash(password);
                user.InviteAcceptedAt = now;
            }
            return user;
        }

        // .local adresleri gerçek bir e-postaya karşılık gelmiyor.
        var admin = CreateUser("Örnek Yönetici", "admin@aiguard.local", UserRole.Admin);
        var reviewer = CreateUser("Örnek Değerlendirici", "reviewer@aiguard.local", UserRole.Reviewer);
        var candidate1 = CreateUser("Örnek Aday 1", "aday1@aiguard.local", UserRole.Candidate);
        var candidate2 = CreateUser("Örnek Aday 2", "aday2@aiguard.local", UserRole.Candidate);
        // Listeleri, aramayı ve atamaları gerçekçi denemek için daha fazla aday (UI1, K-44).
        var moreCandidates = Enumerable.Range(3, ExtraCandidates)
            .Select(i => CreateUser($"Örnek Aday {i}", $"aday{i}@aiguard.local", UserRole.Candidate))
            .ToList();

        var exam = new Exam
        {
            Name = "Örnek Genel Yetenek Sınavı",
            Type = ExamType.GeneralAptitude,
            DurationMinutes = 30,
            // Pencere şu an açık, böylece hemen denenebilir.
            WindowStartAt = now.AddDays(-1),
            WindowEndAt = now.AddDays(7),
            RetentionDays = 30,
            Questions =
            {
                new Question { Order = 1, Text = "2, 4, 8, 16, ... dizisinde sıradaki sayı hangisidir?", Options = ["24", "32", "30", "64"], CorrectOptionIndex = 1 },
                new Question { Order = 2, Text = "Tüm kediler hayvandır. Tekir bir kedidir. Buna göre hangisi kesinlikle doğrudur?", Options = ["Tekir bir hayvandır", "Tüm hayvanlar kedidir", "Tekir bir köpektir"], CorrectOptionIndex = 0 },
                new Question { Order = 3, Text = "Choose the correct option: She ___ to school every day.", Options = ["go", "goes", "going", "gone"], CorrectOptionIndex = 1 },
            },
        };

        exam.Assignments.Add(new ExamAssignment { User = reviewer, Role = AssignmentRole.Reviewer });
        exam.Assignments.Add(new ExamAssignment { User = candidate1, Role = AssignmentRole.Candidate });
        exam.Assignments.Add(new ExamAssignment { User = candidate2, Role = AssignmentRole.Candidate });
        foreach (var candidate in moreCandidates)
        {
            exam.Assignments.Add(new ExamAssignment { User = candidate, Role = AssignmentRole.Candidate });
        }


        db.Users.AddRange(admin, reviewer, candidate1, candidate2);
        db.Users.AddRange(moreCandidates);
        db.Exams.Add(exam);
        await db.SaveChangesAsync(cancellationToken);

        logger.LogInformation(
            "Örnek veri yüklendi ({UserCount} kullanıcı, 1 sınav). Şifre {PasswordState}.",
            4 + ExtraCandidates,
            password is null ? "TANIMLI DEĞİL: kullanıcılar giriş yapamaz" : "Seed:DefaultPassword değerinden");
    }

    /// <summary>
    /// Deney 3 (A6, olay işleme gecikmesi) için sanal adaylar: <c>Seed:LoadTestCandidates</c> kadar
    /// <c>deney01…deneyNN@aiguard.local</c>, şifreleri <c>Seed:DefaultPassword</c>. Yalnızca eksik olanlar ekleniyor;
    /// sınava atanmıyor, her koşunun sınavını ve atamalarını deney betiği açıyor (<c>tests/load</c>).
    /// </summary>
    /// <remarks>
    /// Davetle açılan hesabın şifresi yalnızca e-postadaki bağlantıyla belirlenebiliyor; 50 hesabı tek tek açmak
    /// yerine örnek veriyle aynı yoldan ve yalnızca Development'ta açılıyor (K-06, K-55).
    /// </remarks>
    private async Task SeedLoadTestCandidatesAsync(string? password, CancellationToken cancellationToken)
    {
        if (!int.TryParse(configuration["Seed:LoadTestCandidates"], out var count) || count <= 0)
        {
            return;
        }

        if (count > MaxLoadTestCandidates)
        {
            throw new InvalidOperationException($"Seed:LoadTestCandidates en fazla {MaxLoadTestCandidates} olabilir.");
        }

        if (password is null)
        {
            // Şifresiz sanal aday giriş yapamaz; deney betiği anlamsız hatalar almasın.
            logger.LogWarning("Seed:LoadTestCandidates tanımlı ama Seed:DefaultPassword yok; deney adayları açılmadı.");
            return;
        }

        var wanted = Enumerable.Range(1, count).Select(LoadTestEmail).ToList();
        var normalized = wanted.Select(User.NormalizeEmail).ToList();
        var existing = (await db.Users
                .Where(u => normalized.Contains(u.NormalizedEmail))
                .Select(u => u.NormalizedEmail)
                .ToListAsync(cancellationToken))
            .ToHashSet();

        var now = DateTimeOffset.UtcNow;
        var missing = Enumerable.Range(1, count)
            .Where(i => !existing.Contains(User.NormalizeEmail(LoadTestEmail(i))))
            .Select(i => new User
            {
                FullName = $"Deney Adayı {i:00}",
                Email = LoadTestEmail(i),
                NormalizedEmail = User.NormalizeEmail(LoadTestEmail(i)),
                Role = UserRole.Candidate,
                PasswordHash = passwordHasher.Hash(password),
                InviteAcceptedAt = now,
            })
            .ToList();

        if (missing.Count == 0)
        {
            return;
        }

        db.Users.AddRange(missing);
        await db.SaveChangesAsync(cancellationToken);
        logger.LogInformation("Deney 3 için {Count} sanal aday açıldı (istenen {Total}).", missing.Count, count);
    }
}
