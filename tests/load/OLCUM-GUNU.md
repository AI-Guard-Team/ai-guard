# Deney 3 ölçüm günü (A6, H3)

**Sunucu** Yağmur'un bilgisayarı (Docker), **Locust** Ayşenur'un bilgisayarı (videolar ve sanal adaylar). Her şey
`tests\load` klasöründeki dört dosyaya çift tıklayarak yapılır; IP yazmak, komut girmek gerekmez. Kararlar K-55'te,
betiklerin ayrıntısı `README.md`'de.

Ekranda yeşil `[TAMAM]` sorun yok, sarı `[UYARI]` devam edilebilir, kırmızı `[HATA]` durulur demek; kırmızı satır ne
yapılacağını yazar. Her dosya yeniden çalıştırılabilir, bitmiş adımları atlar.

| Dosya | Kim | Ne zaman |
|---|---|---|
| `DENEY3-KURULUM.cmd` | Ayşenur | **Bir kez, şimdi** (hotspot'ta da olur) |
| `DENEY3-SUNUCU.cmd` | Yağmur | Ölçüm günü, önce |
| `DENEY3-OLCUM.cmd` | Ayşenur | Ölçüm günü, Yağmur'un ekranında "SUNUCU HAZIR" yazınca |
| `DENEY3-ANALIZ.cmd` | Yağmur | Ölçüm bittikten sonra |

## A. Şimdi, bir kez: kurulum (iki bilgisayar aynı ağda, hotspot olur)

Sunucu (16 Aralık'ta yapıldı): `.env` deney değerleri, Docker 8 çekirdek / 12 GB, güvenlik duvarı, saat sunucusu,
uyku kapalı. Yağmur'un bilgisayarında Docker açık olmalı (`DENEY3-SUNUCU.cmd` açar).

**Ayşenur:**

1. Python 3.11 kurulu değilse python.org'dan kurun ("py launcher" seçili kalsın).
2. Depoyu güncelleyin: `git fetch`, `git checkout feature/A6-deney3-olcum`, `git pull`.
3. VeraCrypt kasasını bağlayın; harf önemli değil (E:, K: ...). Betik bütün sürücülerde `\deney3` klasörünü arar.
4. `tests\load\DENEY3-KURULUM.cmd`'ye çift tıklayın. Yaptıkları:
   - Python ortamı ve paketler (ilk seferde birkaç dakika), videoların denetimi (plan 10; azsa sarı uyarı verip sürer. Deney 3 7 videoyla yapıldı, K-55).
   - Sunucuyu ağda kendisi bulur, saat farkını ölçer, prizdeyken uykuyu kapatır.
   - Şifreyi bir kez sorar (Yağmur sözlü söyler; yazarken görünmez). Sunucuda doğrulanır ve bu bilgisayarda yalnızca
     Ayşenur'un Windows hesabının açabileceği şekilde şifreli saklanır; bir daha sorulmaz.
   - 50 sanal adayın rızası ve kayıt fotoğrafı.
   - 10 adaylık deneme koşusu (en fazla 7 dk).
5. Sonunda yeşil **"KURULUM BİTTİ"** yazmalı. Kırmızı hata çıkarsa ekranın fotoğrafını Yağmur'a gönderin.

Sık hatalar:

| Mesaj | Ne yapılır |
|---|---|
| Python 3.11 yok | python.org'dan 3.11 kurun, dosyaya yeniden çift tıklayın |
| `\deney3` klasörü bulunamadı | VeraCrypt kasasını bağlayın (harf önemli değil) |
| Ağda AI-Guard sunucusu bulunamadı | Aynı ağda mısınız? Yağmur `DENEY3-SUNUCU.cmd` çalıştırsın, "SUNUCU HAZIR" yazsın |
| Saat farkı ölçülemedi | Yağmur'un ağı Ortak (Public): `DENEY3-SUNUCU.cmd`'yi yeniden çalıştırıp yönetici izninde Evet desin |
| Sunucuya ulaşılamadı, şifre denenemedi | Ağ değişti ya da sunucu kapalı; şifre yanlış sayılmaz. Sunucu hazır olunca yeniden çalıştırın |
| Hesap 15 dk kilitli | Şifre 5 kez yanlış girilmiş; 15 dk bekleyin |
| tek ve net yüz bulunamadı | O videonun ilk 10 sn'sinde yüz net değil; video değiştirilmeli (Yağmur'a haber) |
| Deneme başarısız | Ölçüme geçilmez; ekranı ve `sonuclar-deneme` klasörünü Yağmur'a gösterin |

## B. Ölçüm günü (ev ağı)

Ölçüm 8–9 saat sürer; akşam başlatıp gece bırakmak en rahatı.

1. **İkiniz:** iki bilgisayarı da ev modemine bağlayın (Yağmur mümkünse kabloyla), prize takın. Telefon hotspot'u
   kullanılmaz (betik zaten izin vermez). Windows Update'i duraklatın (Ayarlar → Windows Update → Duraklat), açık
   uygulamaları kapatın. Ölçüm boyunca iki bilgisayarda da başka iş yapılmaz, kapaklar açık kalır.
2. **Yağmur:** `tests\load\DENEY3-SUNUCU.cmd`'ye çift tıklayın. Docker'ı açar, servisleri başlatır, ağı Özel yapar
   (yönetici izni penceresinde **Evet**), her şeyi denetler. Yeşil **"SUNUCU HAZIR"** çıkınca işlemci/bellek ölçümünü
   başlatır. **Bu pencere ölçüm bitene kadar açık kalır.**
3. **Ayşenur:** VeraCrypt kasasını bağlayın, `tests\load\DENEY3-OLCUM.cmd`'ye çift tıklayın. Sunucuyu
   bulur, denetler, saat farkını ölçer ve 60 koşuyu başlatır. **Pencereyi kapatmayın.**
4. Bitince Ayşenur'un ekranında **"ÖLÇÜM BİTTİ"** yazar ve Masaüstünde `deney3-sonuclar.zip` oluşur. Yağmur kendi
   penceresinde **Ctrl+C**'ye basar.

**Gece kısa bir kesinti olursa** (modem yeniden başladı, ağ birkaç dakika gitti): `DENEY3-OLCUM.cmd` kendisi toparlar.
Kesintide biten koşuyu `sonuclar-hatali\` klasörüne alır (o koşu yeniden yapılır), sunucuyu 30 dk boyunca dakikada bir
arar (IP değiştiyse yeniden bulur) ve kaldığı yerden sürer. Eksik adayla biten ya da yarıda kapanan koşular da her
başlangıçta aynı şekilde yeniden yapılır.

**Uzun kesinti olursa** (bilgisayar kapandı, sunucu 30 dk gelmedi): pencerede kırmızı hata kalır. Sabah aynı sırayla
2. ve 3. adımı tekrarlayın; biten koşular atlanır, ertesi güne kalması sorun değil (saklama görevi kapalı, olaylar
silinmez).

## C. Sonra: analiz (Yağmur)

1. Ayşenur `deney3-sonuclar.zip`'i Yağmur'a verir (USB ya da Drive). İçinde video ya da kare yok; yalnızca koşu
   zamanlamaları (CSV, JSON) ve saat farkı ölçümleri var.
2. Yağmur zipi **Masaüstüne** koyar ve `tests\load\DENEY3-ANALIZ.cmd`'ye çift tıklar. Zip açılır, analiz çalışır,
   çıktı klasörü (`tests\load\sonuclar\analiz`: `ozet.md`, CSV tabloları, grafikler) açılır.
3. Tablolar ve grafikler A6 PR'ına eklenir. Ardından geri alma: sunucuda README 6. adım (`.env` yedeği, `.wslconfig`,
   güvenlik duvarı, uyku); Ayşenur'da `locust-hazirlik.ps1 -Adim temizle` (kayıtlı şifreyi siler; güç ayarlarını
   betik değiştirmeden önce yedeklendiyse geri yükler, yedek yoksa elle geri alınır).

## Elle çalıştırma

Dosyalar şu komutların kısayolu (`tests\load` içinde):

```powershell
powershell -ExecutionPolicy Bypass -File .\sunucu-hazirlik.ps1 -Adim basla|kontrol|ozel|izle|analiz
powershell -ExecutionPolicy Bypass -File .\locust-hazirlik.ps1 -Adim kurulum|hepsi|kontrol|adaylar|deneme|olcum|saat|temizle [-Sunucu IP] [-Videolar klasör]
```
