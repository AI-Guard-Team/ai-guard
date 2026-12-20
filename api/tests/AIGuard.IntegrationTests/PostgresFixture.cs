using AIGuard.Infrastructure;
using AIGuard.Infrastructure.Persistence;
using AIGuard.Infrastructure.Persistence.Interceptors;
using Microsoft.EntityFrameworkCore;
using Npgsql;

namespace AIGuard.IntegrationTests;

/// <summary>
/// Her test sınıfı için boş bir veritabanı açıp göçleri uygular, sonunda siler.
/// </summary>
/// <remarks>
/// ConnectionStrings__Default tanımlı değilse testler atlanır (K-09).
/// Bağlanılan kullanıcının CREATEDB yetkisi olmalı.
///
/// Bağlantı sayısı (CI'daki "53300: too many clients", PostgreSQL varsayılanı max_connections = 100):
/// <list type="bullet">
/// <item>Her sınıfın veritabanı ayrı bir Npgsql havuzu; havuz en yoğun anındaki fiziksel bağlantıları sınıf bitene kadar
/// açık tutuyor (boşta kalma ömrü 300 sn). xUnit 2.5.3 sınıfları ayrı koleksiyon sayıp hepsini birlikte başlatıyor;
/// maxParallelThreads yalnızca iş parçacığını sınırlıyor, await eden test iş parçacığını bırakınca sıradaki sınıf
/// başlıyor. 38 sınıfın veritabanı aynı anda açık kalabiliyordu. Bu yüzden aynı anda en fazla
/// <see cref="MaxConcurrentDatabases"/> sınıf veritabanı açık; diğer sınıflar bağlantı açmadan sırasını bekliyor.</item>
/// <item>HTTP testlerinin test sunucuları (<see cref="TestApi"/>) buraya kaydediliyor ve veritabanı silinmeden önce
/// kapatılıyor. Eskiden hiç kapatılmıyorlardı: test başına bir sunucu, arka plan görevleriyle süreç sonuna kadar
/// çalışıyordu.</item>
/// </list>
/// </remarks>
public sealed class PostgresFixture : IAsyncLifetime
{
    /// <summary>Aynı anda açık sınıf veritabanı sayısı (CI'da 4 çekirdek).</summary>
    public const int MaxConcurrentDatabases = 4;

    private static readonly SemaphoreSlim DatabaseSlots = new(MaxConcurrentDatabases, MaxConcurrentDatabases);

    private readonly List<IAsyncDisposable> _hosts = [];
    private string? _adminConnectionString;
    private string? _databaseName;
    private bool _holdsSlot;

    /// <summary>Geçici test veritabanının bağlantı dizesi; PostgreSQL yoksa null.</summary>
    public string? ConnectionString { get; private set; }

    public async Task InitializeAsync()
    {
        _adminConnectionString = Environment.GetEnvironmentVariable("ConnectionStrings__Default");
        if (string.IsNullOrWhiteSpace(_adminConnectionString))
        {
            return;
        }

        await DatabaseSlots.WaitAsync();
        _holdsSlot = true;
        try
        {
            // Ad yalnızca sabit önek ve Guid'den oluştuğu için SQL'e doğrudan yazılabilir.
            _databaseName = $"aiguard_it_{Guid.NewGuid():N}";
            await using (var admin = new NpgsqlConnection(_adminConnectionString))
            {
                await admin.OpenAsync();
                await using var cmd = new NpgsqlCommand($"CREATE DATABASE \"{_databaseName}\"", admin);
                await cmd.ExecuteNonQueryAsync();
            }

            ConnectionString = new NpgsqlConnectionStringBuilder(_adminConnectionString)
            {
                Database = _databaseName,
            }.ConnectionString;

            await using var db = CreateContext();
            await db.Database.MigrateAsync();
        }
        catch
        {
            ReleaseSlot();
            throw;
        }
    }

    /// <summary>
    /// Bu sınıfın veritabanına bağlanan bir test sunucusunu (WebApplicationFactory) kaydeder; veritabanı silinmeden önce
    /// kapatılır, arka plan görevleri ve bağlantıları onunla biter. <see cref="TestApi"/> kendisi çağırıyor.
    /// </summary>
    public void RegisterHost(IAsyncDisposable host)
    {
        lock (_hosts)
        {
            _hosts.Add(host);
        }
    }

    public AppDbContext CreateContext()
    {
        var builder = new DbContextOptionsBuilder<AppDbContext>();
        DependencyInjection.ConfigureDbContext(builder, ConnectionString!)
            .AddInterceptors(new AppendOnlyInterceptor());
        return new AppDbContext(builder.Options);
    }

    public async Task DisposeAsync()
    {
        try
        {
            List<IAsyncDisposable> hosts;
            lock (_hosts)
            {
                hosts = [.. _hosts];
                _hosts.Clear();
            }

            foreach (var host in hosts)
            {
                try
                {
                    await host.DisposeAsync();
                }
                catch (Exception)
                {
                    // Kapanmayan bir test sunucusu veritabanının silinmesini engellemesin; DROP ... WITH (FORCE)
                    // kalan bağlantılarını zaten kesiyor.
                }
            }

            if (_databaseName is null)
            {
                return;
            }

            // Yalnızca bu sınıfın havuzu; ClearAllPools çalışmakta olan diğer sınıfların boştaki bağlantılarını da
            // kapatıp yeniden açtırıyordu.
            await using (var own = new NpgsqlConnection(ConnectionString))
            {
                NpgsqlConnection.ClearPool(own);
            }

            await using var admin = new NpgsqlConnection(_adminConnectionString);
            await admin.OpenAsync();
            await using var cmd = new NpgsqlCommand($"DROP DATABASE IF EXISTS \"{_databaseName}\" WITH (FORCE)", admin);
            await cmd.ExecuteNonQueryAsync();
        }
        finally
        {
            ReleaseSlot();
        }
    }

    private void ReleaseSlot()
    {
        if (_holdsSlot)
        {
            _holdsSlot = false;
            DatabaseSlots.Release();
        }
    }
}
