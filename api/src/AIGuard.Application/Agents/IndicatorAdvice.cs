using AIGuard.Application.Localization;
using AIGuard.Domain.Enums;

namespace AIGuard.Application.Agents;

/// <summary>Adaya gösterilecek gösterge: ne bulundu ve nasıl giderilir (Y4, UC-08 4a).</summary>
public sealed record IndicatorAdviceView(string Type, string Name, string Message, string Fix);

/// <summary>
/// Göstergelerin adaya yönelik açıklaması. Metin sunucuda üretiliyor ki önyüz ve ajan aynı dili
/// konuşsun; önyüz yalnızca gösteriyor. İstek İngilizceyse İngilizce (K-48).
/// </summary>
public static class IndicatorAdvice
{
    /// <summary>Gelen Uzak Masaüstü göstergesinin ajandaki adı (Y3, WindowsDeviceInspector).</summary>
    public const string IncomingRemoteDesktopName = "Uzak Masaüstü oturumu";

    /// <summary>
    /// macOS'un kendi uzaktan erişimi (Y5/S6, macOS ajanının <c>forbidden-apps.json</c>'ı): hem Ekran Paylaşımı uygulaması hem
    /// Mac'e dışarıdan bağlanılması (<c>screensharingd</c>, <c>ARDAgent</c>). Windows'taki Uzak Masaüstü'nün karşılığı (Y7a).
    /// </summary>
    public const string MacScreenSharingName = "macOS Ekran Paylaşımı";

    /// <summary>
    /// Kurulunca arka planda servis çalıştıran uzak erişim araçları (Y7a, S-32). Servis SYSTEM hesabıyla çalıştığı için
    /// sistem tepsisinden kapatılamıyor; adaya servisi nasıl durduracağı söyleniyor.
    /// </summary>
    private static readonly HashSet<string> RemoteAccessApps = new(StringComparer.OrdinalIgnoreCase) { "AnyDesk", "TeamViewer" };

    private const string Refresh = "Kontrol birkaç saniye içinde kendiliğinden yenilenir.";
    private const string RefreshEn = "The check refreshes by itself within a few seconds.";

    /// <param name="platform">Ajanın işletim sistemi; düzeltme adımı ona göre (Y7a: Windows ve macOS aynı metni görüyordu).
    /// Eski eşleşmelerde boş, Windows sayılıyor.</param>
    public static IndicatorAdviceView For(AgentIndicator indicator, AgentPlatform? platform = null)
    {
        var type = indicator.Type ?? "";
        var name = indicator.Name ?? "";
        var mac = platform == AgentPlatform.MacOS;
        var (message, fix) = ApiLanguage.IsEnglish ? English(type, name, mac) : Turkish(type, name, mac);
        return new IndicatorAdviceView(type, name, message, fix);
    }

    private static (string Message, string Fix) Turkish(string type, string name, bool mac) => type switch
    {
        "VM_DETECTED" => (
            $"Sınav bir sanal makinenin içinde açılmış görünüyor ({name}).",
            "Sınava sanal makine dışında, doğrudan kendi bilgisayarınızdan girin."),
        "FORBIDDEN_APP" when name == MacScreenSharingName => (
            "Mac'inizde Ekran Paylaşımı açık: bilgisayarınıza uzaktan bağlanılmış ya da başka bir ekrana bağlısınız.",
            "Ekran Paylaşımı uygulamasından çıkın. Bilgisayarınıza bağlanan biri varsa Sistem Ayarları → Genel → Paylaşma'dan "
            + $"Ekran Paylaşımı'nı ve Uzaktan Yönetim'i kapatın. {Refresh}"),
        "FORBIDDEN_APP" when name == IncomingRemoteDesktopName => (
            "Bilgisayarınıza Uzak Masaüstü ile bağlanılmış.",
            $"Uzak Masaüstü oturumunu kapatıp sınava bilgisayarın başından girin. {Refresh}"),
        "FORBIDDEN_APP" when RemoteAccessApps.Contains(name) && mac => (
            $"Bilgisayarınızda uzak erişim aracı çalışıyor: {name}.",
            $"{name} uygulamasından menü çubuğundaki simgesi dahil çıkın (Cmd+Q). Uyarı sürüyorsa {name} arka planda çalışıyordur: "
            + $"{name} uygulamasını Uygulamalar klasöründen kaldırın. {Refresh}"),
        "FORBIDDEN_APP" when RemoteAccessApps.Contains(name) => (
            $"Bilgisayarınızda uzak erişim aracı çalışıyor: {name}.",
            $"{name} uygulamasını sistem tepsisi dahil kapatın. Uyarı sürüyorsa {name} arka planda servis olarak çalışıyordur: "
            + $"Başlat'a \"Hizmetler\" yazın, {name} hizmetini seçip Durdur'a basın ya da {name} uygulamasını kaldırın. {Refresh}"),
        "FORBIDDEN_APP" => (
            $"Sınav sırasında açık olmaması gereken bir uygulama çalışıyor: {name}.",
            mac
                ? $"{name} uygulamasından menü çubuğundaki simgesi dahil tamamen çıkın (Cmd+Q). {Refresh}"
                : $"{name} uygulamasını tamamen kapatın (sistem tepsisindeki simgesi dahil). {Refresh}"),
        "VPN_PROXY" => (
            $"VPN veya vekil sunucu etkin: {name}.",
            mac
                ? $"VPN bağlantısını kesin ya da Sistem Ayarları → Ağ → Ayrıntılar → Vekil Sunucular'daki ayarı kapatın. {Refresh}"
                : $"VPN bağlantısını kesin ya da Windows ayarlarındaki vekil sunucu (proxy) ayarını kapatın. {Refresh}"),
        _ => (
            $"Cihazda bir gösterge bulundu: {name}.",
            Refresh),
    };

    private static (string Message, string Fix) English(string type, string name, bool mac) => type switch
    {
        "VM_DETECTED" => (
            $"The exam appears to be open inside a virtual machine ({name}).",
            "Take the exam directly on your own computer, outside the virtual machine."),
        "FORBIDDEN_APP" when name == MacScreenSharingName => (
            "Screen Sharing is active on your Mac: someone is connected to your computer or you are connected to another screen.",
            "Quit the Screen Sharing app. If someone is connected to your Mac, turn off Screen Sharing and Remote Management in "
            + $"System Settings → General → Sharing. {RefreshEn}"),
        "FORBIDDEN_APP" when name == IncomingRemoteDesktopName => (
            "Someone is connected to your computer through Remote Desktop.",
            $"Close the Remote Desktop session and take the exam at the computer itself. {RefreshEn}"),
        "FORBIDDEN_APP" when RemoteAccessApps.Contains(name) && mac => (
            $"A remote access tool is running on your computer: {name}.",
            $"Quit {name}, including its menu bar icon (Cmd+Q). If the warning stays, {name} is running in the background: "
            + $"remove {name} from the Applications folder. {RefreshEn}"),
        "FORBIDDEN_APP" when RemoteAccessApps.Contains(name) => (
            $"A remote access tool is running on your computer: {name}.",
            $"Close {name}, including its system tray icon. If the warning stays, {name} is running as a background service: "
            + $"type \"Services\" in Start, select the {name} service and click Stop, or uninstall {name}. {RefreshEn}"),
        "FORBIDDEN_APP" => (
            $"An app that must not be open during the exam is running: {name}.",
            mac
                ? $"Quit {name} completely, including its menu bar icon (Cmd+Q). {RefreshEn}"
                : $"Close {name} completely (including its icon in the system tray). {RefreshEn}"),
        "VPN_PROXY" => (
            $"A VPN or proxy server is active: {name}.",
            mac
                ? $"Disconnect the VPN or turn off the setting in System Settings → Network → Details → Proxies. {RefreshEn}"
                : $"Disconnect the VPN or turn off the proxy setting in Windows settings. {RefreshEn}"),
        _ => (
            $"An indicator was found on the device: {name}.",
            RefreshEn),
    };
}
