namespace AIGuard.Agent.Core.Signals;

/// <summary>
/// Sunucunun saatine göre düzeltilmiş saat (S-33). Sunucu imzalı sinyalin zamanını kendi saatiyle karşılaştırıyor ve
/// 30 sn'den fazla farkı reddediyor; adayın saati kaymışsa bütün sinyaller reddedilir, göstergeler kaydedilmez.
/// Ajan her sunucu yanıtındaki <c>Date</c> başlığından farkı ölçüp imzadaki zamanı ona göre veriyor.
/// </summary>
/// <remarks>
/// <para>Fark yalnızca TLS ile gelen sunucu yanıtından alınıyor; araya giren biri değiştiremez. Tekrar koruması nonce'la
/// sürüyor; zaman yine sunucunun saatine yakın olduğu için eski sinyal yeniden gönderilemez.</para>
/// <para><c>Date</c> saniye çözünürlüklü ve isteğin gidiş süresi kadar gecikmeli; ölçüm hatası birkaç saniye, sınır 30 sn.
/// Küçük farklar (<see cref="Tolerance"/>) düzeltilmiyor ki doğru saatli bilgisayarda zaman sıçramasın.</para>
/// </remarks>
public sealed class ServerClock(TimeProvider clock)
{
    /// <summary>Bunun altındaki farklar ölçüm hatası sayılıp yok sayılıyor.</summary>
    public static readonly TimeSpan Tolerance = TimeSpan.FromSeconds(2);

    private long _offsetTicks;

    /// <summary>Sunucu saati − yerel saat. Henüz yanıt görülmediyse sıfır.</summary>
    public TimeSpan Offset => TimeSpan.FromTicks(Interlocked.Read(ref _offsetTicks));

    /// <summary>Sunucunun saatine göre şimdiki zaman.</summary>
    public DateTimeOffset GetUtcNow() => clock.GetUtcNow() + Offset;

    /// <summary>Bir sunucu yanıtının <c>Date</c> başlığını işler; başlık yoksa bir şey değişmiyor.</summary>
    public void Observe(DateTimeOffset? serverDate)
    {
        if (serverDate is not { } date)
        {
            return;
        }

        var offset = date - clock.GetUtcNow();
        Interlocked.Exchange(ref _offsetTicks, offset.Duration() <= Tolerance ? 0 : offset.Ticks);
    }
}
