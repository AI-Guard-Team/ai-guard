# Deney 3 ölçüm günü (A6, H3)

İki bilgisayar aynı ev ağına bağlandıktan sonra sırayla yapılacaklar. **Sunucu** Yağmur'un bilgisayarı (Docker),
**Locust** Ayşenur'un bilgisayarı (videolar ve sanal adaylar). Kararlar K-55'te, komutların açıklaması `README.md`'de.

Toplam süre: kurulum ve deneme yaklaşık 30 dk, ölçüm 8–9 saat. Ölçümü akşam başlatıp gece boyunca bırakmak en
rahatı; iki bilgisayar da o süre prizde, kapakları açık ve aynı ağda kalır.

Betikler her adımda ne yapılacağını yazar: yeşil `[TAMAM]`, sarı `[UYARI]` (devam edilebilir), kırmızı `[HATA]`
(düzeltmeden devam edilmez). Her adım yeniden çalıştırılabilir.

## 0. Önceden (bir kez, yapıldı)

Sunucuda 16 Aralık'ta yapıldı; yeniden yapmak gerekmez:

- `.env` deney değerleri (yedek `.env.deney3-yedek`), Docker 8 çekirdek / 12 GB (`.wslconfig`).
- Güvenlik duvarı kuralları (TCP 8080, UDP 123; yalnızca Özel ağ), Windows Saat hizmeti NTP sunucusu.
- Prizdeyken uyku kapalı.

## 1. İkisi de: aynı ağa bağlanın

1. İki bilgisayarı da ev modemine bağlayın. Sunucu mümkünse **kabloyla**; Locust Wi-Fi olabilir.
   Telefon hotspot'u kullanmayın.
2. İkisini de prize takın. Windows Update'i bir haftalığına duraklatın (Ayarlar → Windows Update → Güncelleştirmeleri
   duraklat): ölçüm sırasında yeniden başlatma olmasın.
3. Açık uygulamaları kapatın (tarayıcı, Teams, OneDrive eşitlemesi, oyun istemcileri). Ölçüm sırasında iki
   bilgisayarda da başka iş yapılmaz.

## 2. Yağmur: sunucuyu denetle

Depo kökünde (`c:\ai-guard`), dal `feature/A6-deney3-olcum`:

```powershell
docker compose up -d
powershell -ExecutionPolicy Bypass -File tests\load\sunucu-hazirlik.ps1 -Adim kontrol
```

- **"Ağ profili Public"** çıkarsa: `powershell -ExecutionPolicy Bypass -File tests\load\sunucu-hazirlik.ps1 -Adim ozel`
  (yönetici izni ister), sonra `kontrol`'ü yeniden çalıştırın.
- **"Docker Desktop çalışmıyor"**: Docker Desktop'ı açın, bir dakika bekleyin.
- **Servis çalışmıyor**: `docker compose up -d`, ardından `docker compose logs api --tail 50`.
- Son satır **"Sunucu hazır"** olmalı. Ekrandaki **IP'yi** (`192.168.x.x` gibi) Ayşenur'a söyleyin.
- Sanal adayların şifresini (`.env`'deki `Seed__DefaultPassword`) Ayşenur'a **sözlü ya da ekranda göstererek** verin;
  WhatsApp'a, e-postaya ya da GitHub'a yazmayın.

## 3. Ayşenur: Locust bilgisayarını hazırla

Bir kez: Python 3.11 kurulu olmalı (python.org; kurulumda "py launcher" seçili). Depoyu güncelleyin:

```powershell
cd <ai-guard klasörü>
git fetch
git checkout feature/A6-deney3-olcum
git pull
cd tests\load
```

VeraCrypt kasasını bağlayın; videolar `E:\deney3` içinde olmalı (başka yerdeyse her komuta `-Videolar <klasör>`
ekleyin). Sonra (`SUNUCU_IP` = Yağmur'un verdiği IP):

```powershell
powershell -ExecutionPolicy Bypass -File .\locust-hazirlik.ps1 -Sunucu SUNUCU_IP -Adim kontrol
```

Denetlenenler: Python 3.11, sanal ortam ve paketler (ilk seferde birkaç dakika), 10 video, sunucuya erişim, saat
farkı, uyku ayarı. Sık hatalar:

| Mesaj | Ne yapılır |
|---|---|
| Python 3.11 yok | python.org'dan 3.11 kurun, PowerShell'i kapatıp açın |
| `E:\deney3` yok | VeraCrypt kasasını E: harfiyle bağlayın |
| Sunucuya ulaşılamadı | Aynı ağda mısınız? Yağmur `kontrol` çalıştırsın (profil Özel, Docker açık). IP doğru mu? |
| Saat farkı ölçülemedi | Yağmur'un `kontrol`'ünde "Saat sunucusu" TAMAM mı? |
| Fark 200 ms'den büyük | İki bilgisayarda Ayarlar → Saat ve dil → "Şimdi eşitle", sonra yeniden `kontrol` |

## 4. Ayşenur: sanal adaylar (bir kez)

```powershell
powershell -ExecutionPolicy Bypass -File .\locust-hazirlik.ps1 -Sunucu SUNUCU_IP -Adim adaylar
```

Şifreyi sorar (yazarken görünmez). 50 adayın her biri için "hazır" ya da "kayıt fotoğrafı yüklendi" yazar.
**"tek ve net yüz bulunamadı"** çıkarsa o videonun ilk 10 saniyesinde yüz net görünmüyor: videoyu değiştirip adımı
yeniden çalıştırın (hazır olanlar atlanır).

## 5. Ayşenur: deneme koşusu

```powershell
powershell -ExecutionPolicy Bypass -File .\locust-hazirlik.ps1 -Sunucu SUNUCU_IP -Adim deneme
```

10 adayla en fazla 7 dk. Sonunda **"Deneme başarılı"** ve "Hazır aday: 10 / 10" görünmeli. Başarısızsa ölçüme
geçmeyin; ekrandaki aday hatalarını ve `sonuclar-deneme\<tarih>` klasörünü Yağmur'a gösterin.

## 6. Ölçüm (8–9 saat)

Sıra önemli: önce sunucuda izleme, sonra Locust.

**Yağmur** (ayrı bir PowerShell penceresinde, depo kökünde; pencere ölçüm bitene kadar açık kalır):

```powershell
powershell -ExecutionPolicy Bypass -File tests\load\sunucu-hazirlik.ps1 -Adim izle
```

**Ayşenur:**

```powershell
powershell -ExecutionPolicy Bypass -File .\locust-hazirlik.ps1 -Sunucu SUNUCU_IP -Adim olcum
```

- Önce saat farkını ölçer, sonra 60 koşuyu karışık sırada çalıştırır (her koşu en fazla 7 dk + 30 sn ara), en sonda
  saat farkını yeniden ölçer. Pencereyi kapatmayın.
- **Yarıda kalırsa** (elektrik, ağ, kapanma): iki bilgisayarı yeniden hazırlayın (2. ve 3. adımlardaki `kontrol`),
  Yağmur `izle`'yi yeniden başlatsın, Ayşenur `olcum`'u aynı komutla yeniden çalıştırsın. Biten koşular atlanır,
  `kaynak.csv`'ye eklenmeye devam edilir. Saklama görevi kapalı olduğu için ertesi gün devam etmek sorun değil.
- Bittiğinde "Tamamlanan koşu: 60 / 60" ve "Ölçüm bitti" yazar. Yağmur `izle` penceresinde **Ctrl+C**'ye basar.

## 7. Sonuçları Yağmur'a ver

Ayşenur `tests\load\sonuclar` klasörünü zipler ve Yağmur'a verir (USB bellek ya da Drive). Klasörde video ya da
kare yoktur; yalnızca koşu zamanlamaları (CSV, JSON) ve saat farkı ölçümleri vardır.

Yağmur zipi `c:\ai-guard\tests\load\sonuclar\` içine açar. Orada zaten `kaynak.csv` vardır; koşu klasörleri
(`01_a…`, `02_a…`) ve `saat_farki.csv` onun yanına gelir. Sonra:

```powershell
powershell -ExecutionPolicy Bypass -File tests\load\sunucu-hazirlik.ps1 -Adim analiz
```

Saat farkı olarak `saat_farki.csv`'deki ölçüm öncesi ve sonrası değerlerin ortalaması kullanılır. Çıktılar
`tests\load\sonuclar\analiz\` altına yazılır: `ozet.md`, `kosular.csv`, `kosullar.csv`, `kruskal_wallis.csv`,
grafikler (`*.png`). `eslesen_olay` sütunu `olculebilir_olay`'dan belirgin azsa saat farkı yanlıştır.

Tablolar ve grafikler A6 PR'ına (`docs/`) eklenir; ardından README 6. adımdaki geri alma yapılır (`.env` yedeği,
`.wslconfig`, güvenlik duvarı kuralları, uyku ayarı). Ayşenur da uyku ayarını geri alır:
`powercfg /change standby-timeout-ac 30` (ya da Ayarlar → Sistem → Güç).
