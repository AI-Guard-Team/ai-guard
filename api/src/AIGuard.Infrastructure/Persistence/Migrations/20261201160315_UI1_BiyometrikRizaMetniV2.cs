using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace AIGuard.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class UI1_BiyometrikRizaMetniV2 : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.InsertData(
                table: "consent_texts",
                columns: new[] { "id", "body", "published_at", "title", "type", "version" },
                values: new object[] { new Guid("6f1e2d0a-5b7c-4c39-9a51-0c2f6d8e1a03"), "Bu metin, 6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) kapsamında kayıt fotoğrafınızdan elde edilen biyometrik verinin nasıl işlendiğini açıklar.\n\nİşlenen veri: Sınav sorumlusunun sisteme yüklediği kayıt fotoğrafınızdan (vesikalık) bir yüz vektörü (sayısal yüz şablonu) çıkarılır. Fotoğraf ancak siz bu rızayı verdikten sonra yüklenebilir. Fotoğrafın kendisi saklanmaz; vektör çıkarıldıktan hemen sonra silinir. Yüz vektörü KVKK'ya göre özel nitelikli kişisel veridir.\n\nAmaç: Yüz vektörü yalnızca sınav başında ve sınav sırasında kimliğinizi doğrulamak, yani sınava sizin girdiğinizi kontrol etmek için kullanılır.\n\nHukuki sebep: Açık rızanız (KVKK madde 6).\n\nSaklama: Yüz vektörü şifreli olarak saklanır. Son sınavınızdan 30 gün sonra ya da rızanızı geri aldığınızda silinir.\n\nErişim: Yüz vektörünü hiçbir kullanıcı göremez ve indiremez; yalnızca sistem kimlik eşleştirmesi için kullanır.\n\nRızanızı geri alma: Rızanızı profil sayfanızdan istediğiniz zaman geri alabilirsiniz. Bu durumda yüz vektörünüz silinir ve süren sınav oturumunuz iptal edilir. Rıza vermemeniz ya da geri almanız durumunda sınavı biyometrik olmayan alternatif bir yöntemle yapmak için sınavı düzenleyen birime başvurabilirsiniz.\n\nHaklarınız: KVKK madde 11 kapsamındaki haklarınızı (bilgi talep etme, düzeltme, silme vb.) kullanmak için sınavı düzenleyen birime başvurabilirsiniz.\n\nYukarıdaki bilgileri okudum. Sınav sorumlusunun yükleyeceği kayıt fotoğrafımdan elde edilecek yüz vektörünün kimlik doğrulama amacıyla işlenmesine açık rıza veriyorum.", new DateTimeOffset(new DateTime(2026, 12, 1, 0, 0, 0, 0, DateTimeKind.Unspecified), new TimeSpan(0, 0, 0, 0, 0)), "Biyometrik veri aydınlatma metni ve açık rıza", "Biometric", "kvkk-biometric-v2" });
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DeleteData(
                table: "consent_texts",
                keyColumn: "id",
                keyValue: new Guid("6f1e2d0a-5b7c-4c39-9a51-0c2f6d8e1a03"));
        }
    }
}
