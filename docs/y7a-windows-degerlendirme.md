# Y7a · Windows ajanı değerlendirmesi (sanal makine denemesi)

Windows ajanının Y3 ve Y4'te fiziksel bilgisayarda yapılamayan denemeleri, bir VirtualBox Windows 11 konuğunda gerçek uygulamalarla yapıldı. Kurallar: `docs/MIMARI-KARARLAR.md` K-22 ve K-25. Önceki denemeler: `docs/y3-windows-deneme-notlari.md`, `docs/y4-windows-deneme-notlari.md`.

*Son güncelleme: 1 Aralık 2026 (Y7a)*

## Özet

- 14 senaryo denendi. İlk turda 12'si beklendiği gibi sonuçlandı; kalan iki sorun aynı kartta düzeltilip yeniden denendi (04b, 04c, 14b). Açık sorun kalmadı.
- **Sanal makine:** VirtualBox konuğu Guest Additions kuruluyken de kaldırılmışken de `VM_DETECTED` üretti.
- **Yasaklı yazılım:** Gerçek Zoom, Discord, TeamViewer, AnyDesk ve OBS'nin beşi de doğru adla geldi; yalnızca kurulu olmaları gösterge üretmedi.
- **Ağ:** Cloudflare WARP, WireGuard tüneli ve Windows vekil ayarı `VPN_PROXY` üretti; bağlantı kesilince gösterge aynı oturumda kayboldu.
- **Uzak Masaüstü:** Ana bilgisayardan RDP ile bağlanılıp ajan o oturumda açılınca "Uzak Masaüstü oturumu" geldi.
- **SmartScreen:** İnternetten inmiş exe'de uyarı çıktı; kılavuzdaki "Ek bilgi → Yine de çalıştır" adımlarıyla ajan yönetici izni istemeden açıldı.
- **İşlemci:** Konukta tek çekirdeğe göre %0,60; hedef %5'in altı.
- **Denemede bulunup düzeltilenler:**
  - **Uzak erişim servisleri (S-32):** TeamViewer'ın arka plan servisi de artık AnyDesk'inki gibi gösterge üretiyor. Aday sayfası servisin "Hizmetler"den nasıl durdurulacağını anlatıyor; servisler durdurulunca gösterge kayboldu.
  - **Adayın saati (S-33):** Ajan imza zamanını sunucunun saatine göre veriyor; konuğun saati kaymışken de bütün sinyaller kabul edildi.

## Ortam

- **Ana bilgisayar:**
  - Windows 11 Home.
  - API, web, vision ve PostgreSQL Docker'da (`dev`, 1 Aralık 2026).
- **Konuk:**
  - VirtualBox 7.2.12, Windows 11 Pro 25H2 (26200).
  - 3 çekirdek, 4 GB, NAT.
  - Guest Additions 7.2.12 kurulu (senaryo 12'de kaldırıldı).
- **Ajan:**
  - `publish-windows.ps1 -ApiBaseUrl http://localhost:8080 -AllowedOrigins http://localhost:5173` ile üretilen tek dosya `aiguard-agent.exe` (45,3 MB).
  - Konukta normal kullanıcı olarak, yönetici izni olmadan çalıştı.
  - Konuktan API'ye `netsh portproxy` ile `127.0.0.1:8080 → 10.0.2.2:8080` üzerinden gidildi. Ajanın "https dışında yalnızca localhost" kuralı korundu.
- **Aday ve oturum:**
  - Her senaryo için ayrı sınav ve oturum açıldı (`aday2@aiguard.local`).
  - Rıza kabul edilip oturum `AgentPairing`'e geçti.
  - Kod `POST /api/sessions/{id}/agent-code` ile alınıp konukta `127.0.0.1:47321/pair`'e, `Origin: http://localhost:5173` başlığıyla gönderildi.
- **Uygulamalar:** winget ile kuruldu: Zoom, Discord, TeamViewer, AnyDesk, OBS Studio, Cloudflare WARP, WireGuard.
- **Saat:** Konuğun saati denemelerden önce API'nin `Date` başlığına eşitlendi; 14 ve 14b'de bilerek ileri alındı.

## Sonuçlar

Her senaryoda bakılanlar:
- `events`: olay türü, kaynak ve payload;
- `agent_signals`: son sinyalin göstergeleri ve imza geçerliliği;
- adayın gördüğü `GET /api/sessions/{id}/agent` yanıtı ve sınav öncesi sayfası.

| # | Ortam ve denenen | Beklenen | Sonuç |
|---|---|---|---|
| 01 | Guest Additions kurulu konuk | `VM_DETECTED` VirtualBox | `VM_DETECTED` VirtualBox, ayrıntı `wmi, bios, registry, service:VBoxGuest, service:VBoxMouse, service:VBoxSF, service:VBoxService`. Skor katkısı 10, oturum `AgentPairing`'de kaldı. Sayfada "Sınav bir sanal makinenin içinde açılmış görünüyor (VirtualBox)" ve gerekçeyle devam |
| 02 | Zoom, Discord, TeamViewer, AnyDesk, OBS kurulu, hepsi kapalı | Yalnızca `VM_DETECTED` | Yalnızca `VM_DETECTED`; kurulum izi gösterge üretmedi |
| 03 | Beş uygulama normal kullanıcıyla açık, OBS `--startvirtualcam` ile | `FORBIDDEN_APP` × 5 | Beşi de geldi: Zoom (`Zoom.exe`), Discord (`Discord.exe`), TeamViewer (`TeamViewer.exe`), AnyDesk (`AnyDesk.exe`), OBS Studio (sanal kamera) (`obs64.exe`) |
| 04 | Uygulamalar kapalı, kurulumla gelen AnyDesk ve TeamViewer servisleri çalışıyor | İkisi de gösterge | İlk tur: AnyDesk servisi (`AnyDesk.exe`, SYSTEM) `FORBIDDEN_APP` üretti, TeamViewer servisi (`TeamViewer_Service.exe`) üretmedi. Düzeltildi (S-32, #49), 04b'de yeniden denendi |
| 04b | 04, düzeltmeden sonra | İkisi de gösterge, servisi durdurma talimatı | `FORBIDDEN_APP` AnyDesk (`AnyDesk.exe`) ve TeamViewer (`TeamViewer_Service.exe`). Sayfada "Bilgisayarınızda uzak erişim aracı çalışıyor" ve "Hizmetler"den durdurma adımı |
| 04c | 04b'deki oturumda iki servis durduruldu | Göstergeler kaybolur | 40 sn sonra yalnızca `VM_DETECTED` kaldı |
| 05 | Cloudflare WARP açık, bağlı değil | `VPN_PROXY` Cloudflare WARP | `VPN_PROXY` Cloudflare WARP (`Cloudflare WARP.exe`) |
| 06 | WARP bağlı (`warp=on`) | Uygulama ve bağdaştırıcı | İkisi de geldi; bağdaştırıcı `Cloudflare WARP Interface Tunnel (CloudflareWARP)` |
| 07 | 06'daki oturumda WARP kesildi, uygulama kapandı | Göstergeler kaybolur | 40 sn sonra son sinyalde ve aday görünümünde yalnızca `VM_DETECTED` kaldı |
| 08 | WireGuard tüneli açık (`/installtunnelservice`) | Uygulama ve bağdaştırıcı | `VPN_PROXY` WireGuard (`wireguard.exe`) ve `VPN bağdaştırıcısı` `WireGuard Tunnel (y7a-deneme)` |
| 09 | Ayarlar → Ara sunucu: `127.0.0.1:3128` | `VPN_PROXY` vekil | `VPN_PROXY` "Vekil sunucu (Windows ayarı)" `127.0.0.1:3128`. Vekil açıkken de 9 sinyalin 9'u geçerli |
| 10 | Exe `Zone.Identifier` ZoneId=3 ile (internetten inmiş gibi) açıldı | SmartScreen; Ek bilgi → Yine de çalıştır | "Windows protected your PC", Publisher: Unknown publisher. "Run anyway" ile ajan açıldı, yönetici izni istenmedi |
| 11 | Ana bilgisayardan Microsoft Remote Desktop istemcisiyle başka bir yerel kullanıcıyla bağlanıldı, ajan RDP oturumunda çift tıklamayla açıldı | `FORBIDDEN_APP` Uzak Masaüstü oturumu | `FORBIDDEN_APP` "Uzak Masaüstü oturumu", ayrıntı `gelen bağlantı (SM_REMOTESESSION)`. Sayfada "Bilgisayarınıza Uzak Masaüstü ile bağlanılmış" |
| 12 | Guest Additions kaldırıldı, konuk yeniden başlatıldı | `VM_DETECTED` (WMI, BIOS) | `VM_DETECTED` VirtualBox, ayrıntı `wmi, bios` |
| 13 | 12'deki ajan eşleşmiş, 60 sn | Ortalama %5 altı | 359 ms işlemci süresi: tek çekirdeğe göre %0,60, üç çekirdeğe göre %0,20; bellek 72 MB |
| 14 | Konuğun saati 2 dk ileri | Sinyaller kabul edilir | İlk tur: 35 sn'de 7 sinyalin 7'si `AGENT_SIGNAL_INVALID` `{"reason":"stale"}`, risk 95, `VM_DETECTED` kaydedilmedi. Düzeltildi (S-33, #49), 14b'de yeniden denendi |
| 14b | 14, düzeltmeden sonra (konuk saati 83 sn ileri) | Sinyaller kabul edilir | 10 sinyalin 10'u geçerli; yalnızca `VM_DETECTED`, risk 10 |

Senaryo 14'ün ilk turu dışında gelen sinyallerin hepsinin imzası geçerliydi. Her gösterge oturumda bir kez olay oldu, sinyal başına tekrar yok (S-11).

## Denemede bulunup düzeltilenler

Düzeltmeler ayrı PR'da (#49); karar kayıtları (K-53, S-32, S-33) da orada. Yeniden deneme sonuçları bu belgede.

### S-32 · Uzak erişim servisleri

**Bulunan:** AnyDesk ve TeamViewer kurulunca otomatik başlayan bir servis kuruyor.
- AnyDesk'in servisi de `AnyDesk.exe`: aday uygulamayı açmasa da gösterge oluşuyordu, ama düzeltme metni yalnızca "sistem tepsisinden kapatın" diyordu. Servis SYSTEM hesabıyla çalıştığı için bu işe yaramıyor.
- TeamViewer'ın servisi `TeamViewer_Service.exe` listede yoktu. Gözetimsiz erişim açıksa bilgisayara dışarıdan bağlanılabilir ama gösterge oluşmuyordu.

**Düzeltme:**
- `forbidden-apps.json`: TeamViewer'a `TeamViewer_Service.exe` eklendi; iki araç aynı davranıyor.
- `IndicatorAdvice`: AnyDesk ve TeamViewer için ayrı metin ("uzak erişim aracı"); uyarı sürerse "Hizmetler"den servisi durdurma ya da uygulamayı kaldırma adımı.
- Yeniden deneme: 04b'de iki servis de geldi; 04c'de servisler durdurulunca göstergeler kayboldu.

### S-33 · Adayın saati

**Bulunan:** Sunucu imzalı sinyalin zamanını kendi saatiyle karşılaştırıyor; fark 30 sn'yi aşarsa sinyal `stale` diye reddediliyor (`AgentSignalService.MaxClockSkew`). Adayın saati kaymışsa bütün sinyaller reddediliyor, her biri risk puanı oluyor ve gerçek göstergeler (ör. `VM_DETECTED`) hiç kaydedilmiyordu. 24 Kasım'daki ilk denemede konuğun saati 8 saat kaymıştı: 22 olay, risk 344.

**Düzeltme (K-53, #49):** Ajan her sunucu yanıtındaki HTTP `Date` başlığından sunucu saatiyle farkı ölçüyor ve imzadaki zamanı buna göre veriyor (`ServerClock`).
- Fark eşleşme yanıtından alındığı için ilk sinyal de doğru zamanla gidiyor.
- Sinyal yanıtlarında da yenileniyor; aday saatini sınav sırasında değiştirirse en geç bir sonraki sinyal düzelir.
- API değişmedi; sunucunun 30 sn kuralı ve nonce ile tekrar koruması aynen sürüyor.
- Yeniden deneme: 14b'de konuğun saati 83 sn ileriyken 10 sinyalin 10'u geçerli sayıldı.

## macOS sonuçlarıyla karşılaştırma (Y7b)

Şeyma'nın macOS tablosu (12 satır) ile bu tablo yan yana konuldu. Gösterge türleri ve adlar iki platformda aynı: Zoom, Microsoft Teams, AnyDesk, TeamViewer, OBS Studio (sanal kamera), Cloudflare WARP, "VPN bağdaştırıcısı", "Vekil sunucu (… ayarı)". Platforma özgü olanlar tasarım gereği farklı: sanal makine adı (`VirtualBox` / `Apple Sanal Makine`), uzaktan erişim (`Uzak Masaüstü oturumu` / `macOS Ekran Paylaşımı`), ayrıntıdaki süreç adları (`.exe` uzantılı ve uzantısız).

Bulunan uyuşmazlıklar:

- **Düzeltme metni platforma bakmıyordu (düzeltildi).** Mac'teki aday da "Windows ayarlarındaki vekil sunucu", "sistem tepsisi" ve "Başlat → Hizmetler" adımlarını görüyordu. `IndicatorAdvice` artık eşleşmedeki işletim sistemine (`AgentPairing.Platform`) göre metin seçiyor: macOS'ta Cmd+Q, menü çubuğu, Sistem Ayarları → Ağ → Vekil Sunucular, uzak erişim aracı için uygulamayı kaldırma.
- **macOS Ekran Paylaşımı genel metin alıyordu (düzeltildi).** Windows'taki Uzak Masaüstü gibi özel metin eklendi: Ekran Paylaşımı uygulamasından çıkma ve Sistem Ayarları → Genel → Paylaşma'dan Ekran Paylaşımı ile Uzaktan Yönetim'i kapatma.
- **Uzak erişim servisleri:** Windows'ta TeamViewer'ın arka plan servisi artık sayılıyor (S-32). macOS listesinde TeamViewer için yalnızca `TeamViewer` süreci var; Mac'te uygulama kapalıyken arka planda kalan süreç olup olmadığı denenmedi. Y7b'de "uygulama kapalı" satırıyla denenmeli.
- **macOS tablosunda:** özet satırı "13 satır" ve "Discord adlı süreç" diyor ama tabloda 12 satır var, Discord satırı yok.
- **Yalnızca bir tarafta denenenler:** Windows'ta Guest Additions'sız konuk, kurulu ama kapalı uygulamalar, saat kayması ve işlemci ölçümü; macOS'ta Teams gerçek uygulamayla (Windows'ta Y3'te fiziksel bilgisayarda).

## Kanıtlar

Ekran görüntüleri ve veritabanı/API çıktıları repoya eklenmedi (yalnızca sonuçlar bu belgede). Dosyalar `Y7a-kanit` klasöründe ekiple paylaşılıyor, senaryo numarasıyla:

- `NN-<senaryo>.txt`: oturum kimliği, ajanın süreç bilgisi, eşleşme yanıtı, `exam_sessions`, `agent_pairings`, `events`, `agent_signals` sorguları ve aday görünümü.
- `NN-<senaryo>.png`: konuğun ekranı (ajan penceresi, açık uygulamalar, SmartScreen, RDP penceresi).
- `NN-<senaryo>-aday-sayfasi.png`: adayın sınav öncesi sayfası (aynı oturum, tarayıcı ana bilgisayarda).
- Tablo: `Y7a-Windows-ajan-degerlendirme.xlsx` ("Windows" sayfası; Y7b'nin macOS sayfası aynı dosyada).

## Denemeden sonra

- RDP kapatıldı, deneme kullanıcısı silindi, NAT yönlendirmesi kaldırıldı.
- Konuk denemeden önce alınan anlık görüntüye döndürüldü; kurulan uygulamalar ve deneme ayarları konukta kalmadı.

## Sınırlılıklar

- **VMware konuğu** gerçek bir sanal makinede denenmedi; VMware tespiti birim testlerinde. VirtualBox denemesi aynı okuma yollarını (WMI, BIOS, kayıt defteri, servis) doğruluyor; ürün adları farklı.
- **WireGuard:** Ortada gerçek bir WireGuard sunucusu yoktu; tünel konukta açıldı, uç adresi yerel. Ajan bağdaştırıcının açık olmasına bakıyor, el sıkışmaya bakmıyor.
- **SmartScreen:** Exe bir web sunucusundan indirilmedi; internetten inmiş gibi `Zone.Identifier` ile işaretlendi. Windows'un uyarıyı göstermesi için gereken işaret aynı.
- **Aday sayfası:** Görüntüler ana bilgisayardaki tarayıcıdan alındı. Uyarılar sunucudan geldiği için konuktaki tarayıcıda da aynı içerik görünür; tarayıcı ile ajanın aynı bilgisayarda olması (Y1) bu denemenin konusu değildi.
