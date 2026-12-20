# Y7b · macOS ajanı değerlendirmesi

macOS ajanı fiziksel Mac'te ve bir Parallels konuğunda denendi. Kurallar: `docs/MIMARI-KARARLAR.md` K-22 (macOS paragrafı). Önceki denemeler: `docs/y5-macos-deneme-notlari.md`, `docs/s6-macos-deneme-notlari.md`. Windows karşılığı: `docs/y7a-windows-degerlendirme.md`.

*Son güncelleme: 1 Aralık 2026 (Y7b)*

## Özet

- 12 satır denendi. Hepsi beklenen sonucu verdi. Yanlış alarm sayısı 0.
- **Boş masaüstü:** Hiçbir şey açık değilken ve WARP kapalıyken gösterge yok. Arkada çalışan `CloudflareWARP` servisi ile macOS'un boştaki `utun0`–`utun5` arayüzleri sayılmadı.
- **Yasaklı yazılım:** Zoom, Microsoft Teams, AnyDesk, TeamViewer ve OBS beklenen adla geldi.
- **Ağ:** Cloudflare WARP açıkken ve bağlıyken `VPN_PROXY` üretti. Sistem Web Proxy (HTTP) ayarı "Vekil sunucu (macOS ayarı)" üretti; ölçümden sonra ayar kapatıldı.
- **Sanal makine:** Parallels konuğunda ajan `VM_DETECTED` / `Apple Sanal Makine` bildirdi. Sınav sayfasında uyarı göründü.
- **Ekran Paylaşımı:** Konuk ana Mac'e bağlanınca `screensharingd` ve `ScreensharingAgent` geldi. Uyarı sınav ekranında görünüp videoya alındı.
- **Pencere kapatılınca:** AnyDesk süreci `AnyDesk` adıyla kaldı; bu ad zaten listede. TeamViewer kapandıktan sonra çalışan süreç kalmadı. macOS listesine yeni ad eklenmedi.

## Ortam

- **Fiziksel Mac:** Apple Silicon (arm64). Ajan kullanıcı modunda, `/Applications/AI-Guard Ajanı`.
- **Konuk:** Parallels Desktop, macOS konuğu. Model `VirtualMac2,1` / Apple Virtual Machine. Ürün adı konukta görünmüyor; gösterge adı bu yüzden `Apple Sanal Makine`.
- **Ekran Paylaşımı:** Konuk ana Mac'e `vnc://` ile bağlandı. Kayıt ana Mac'te alındı.
- **Aday:** `aday2@aiguard.local`. Sanal makine oturumu `96f3dd2f-c454-4cf9-a9f4-a346fd79c207`.
- **Uygulamalar:** Zoom, Microsoft Teams, Cloudflare WARP, AnyDesk, TeamViewer, OBS. Ölçüm bitince AnyDesk, TeamViewer ve OBS kaldırıldı. Akşamki bakış için AnyDesk ve TeamViewer yeniden kuruldu, pencereler kapatıldı, süreç listesine bakıldı.

## Sonuçlar

Tablo ekip dosyasının MacOS sayfasında. 12 satır:

| # | Ortam | Denenen | Sonuç |
|---|---|---|---|
| 01 | Fiziksel Mac | Hiçbir şey açık değil | Boş liste. Yanlış alarm yok |
| 02 | Fiziksel Mac | Zoom açık | `FORBIDDEN_APP` Zoom. Ayrıntı: `zoom.us` |
| 03 | Fiziksel Mac | Microsoft Teams açık | `FORBIDDEN_APP` Microsoft Teams. Ayrıntı: `MSTeams` |
| 04 | Fiziksel Mac | WARP kapalı | Boş liste. Arkada çalışan `CloudflareWARP` servisi gösterge üretmedi |
| 05 | Fiziksel Mac | WARP açık, bağlı değil | `VPN_PROXY` Cloudflare WARP |
| 06 | Fiziksel Mac | WARP bağlı | `VPN_PROXY` Cloudflare WARP ve `VPN bağdaştırıcısı`. Ayrıntı: `utun6` |
| 07 | Fiziksel Mac | Web Proxy (HTTP) açık, `127.0.0.1:9` | `VPN_PROXY` "Vekil sunucu (macOS ayarı)". Ayrıntı: `HTTP 127.0.0.1:9`. Ölçümden sonra kapatıldı |
| 08 | Parallels konuğu | Ajan sanal makinenin içinde | `VM_DETECTED` Apple Sanal Makine. Sayfada "Sınav bir sanal makinenin içinde açılmış görünüyor (Apple Sanal Makine)" |
| 09 | Ana Mac, konuk bağlı | Ekran Paylaşımı | `FORBIDDEN_APP` macOS Ekran Paylaşımı. Ayrıntı: `screensharingd`, `ScreensharingAgent`. Sayfadaki uyarı videoya alındı |
| 10 | Fiziksel Mac | AnyDesk açık | `FORBIDDEN_APP` AnyDesk. Ayrıntı: `AnyDesk` |
| 11 | Fiziksel Mac | TeamViewer açık | `FORBIDDEN_APP` TeamViewer. Ayrıntı: `TeamViewer` |
| 12 | Fiziksel Mac | OBS açık | `FORBIDDEN_APP` OBS Studio (sanal kamera). Ayrıntı: `OBS`, `obs` |

## Pencere kapatılınca kalan süreç (1 Aralık akşamı)

Windows'ta TeamViewer penceresi kapanınca `TeamViewer_Service.exe` çalışmaya devam ediyordu (S-32, Y7a). Mac'te aynı bakış yapıldı. Sınav sayfası bu bakışta yeniden açılmadı; çalışan süreç adları okundu. Ajan listeyle birebir eşleştirdiği için ad aynıysa mevcut satır geçerlidir.

- **AnyDesk:** Pencere kapatıldı. İki süreç duruyordu, ikisinin de adı `AnyDesk`. Liste bu adı zaten içeriyor. Yeni ad eklenmedi.
- **TeamViewer:** Pencere kapatıldı. Çalışan süreç yoktu. Paketin içinde `TeamViewer_Service` dosyası var, çalışmıyordu. Windows listesine eklenen `TeamViewer_Service.exe` macOS listesine eklenmedi.

## Windows sonuçlarıyla karşılaştırma (Y7a)

Gösterge türleri ve adlar iki platformda aynı: Zoom, Microsoft Teams, AnyDesk, TeamViewer, OBS Studio (sanal kamera), Cloudflare WARP, "VPN bağdaştırıcısı", "Vekil sunucu (… ayarı)".

Tasarım gereği farklı olanlar: sanal makine adı (`VirtualBox` / `Apple Sanal Makine`), uzaktan erişim (`Uzak Masaüstü oturumu` / `macOS Ekran Paylaşımı`), ayrıntıdaki süreç adları (`.exe` uzantılı ve uzantısız).

- **Düzeltme metni** eşleşmedeki işletim sistemine göre seçiliyor (Y7a, #49). macOS adayı Cmd+Q, menü çubuğu ve Sistem Ayarları adımlarını görür. Ekran Paylaşımı'nın ayrı bir metni var.
- **Arka plan servisi** Windows'ta yakalanıyor. Bu Mac'te TeamViewer kapanınca servis süreci kalmadı.
- **Discord** bu tabloda yok. Resmi istemci bu denemede kullanılmadı.

## Kanıtlar

Ekran görüntüsü ve video repoya eklenmedi.

- Değerlendirme tablosu ekip dosyasının MacOS sayfasında (12 satır ve alttaki özet).
- Ekran Paylaşımı uyarısı: sınav ekranı kaydı, 1 Aralık.
- Sanal makine uyarısı: sınav ekranı kaydı, 1 Aralık. Parallels deneme süresi bittiğinde canlı tekrar olmayacağı için kayıt kanıttır.

## Sınırlılıklar

- **VMware Fusion konuğu** denenmedi. Apple Silicon'da Fusion macOS konuğu açmıyor. Ürün adı konukta görünmediği için Parallels sonucu `Apple Sanal Makine`. Ayrıntı `docs/y5-macos-deneme-notlari.md`.
- **WireGuard ve diğer VPN uygulamaları** bu tabloda canlı açılmadı. Canlı VPN denemesi Cloudflare WARP'ın üç durumu.
- **ARDAgent** Ekran Paylaşımı listesinde duruyor; bu bağlantıda çalıştığı görülmedi. Görülenler `screensharingd` ve `ScreensharingAgent`.
- **Pencere kapatma bakışı** süreç adıyla yapıldı. AnyDesk için sınav sayfası ikinci kez açılmadı.
