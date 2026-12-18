using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace AIGuard.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class K62_GuvenlikDamgasi : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.AddColumn<string>(
                name: "security_stamp",
                table: "users",
                type: "character varying(32)",
                maxLength: 32,
                nullable: false,
                defaultValue: "");

            // Var olan kullanıcılara da rastgele damga: boş değer herkeste aynı olurdu (K-62). Önceden verilmiş erişim
            // belirteçlerinde damga olmadığı için bir sonraki istekte reddediliyor; istemci yenileme belirteciyle yenisini alıyor.
            migrationBuilder.Sql("UPDATE users SET security_stamp = replace(gen_random_uuid()::text, '-', '');");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropColumn(
                name: "security_stamp",
                table: "users");
        }
    }
}
