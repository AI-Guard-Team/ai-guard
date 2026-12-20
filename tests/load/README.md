# Deney 3: olay işleme gecikmesi (A6, H3)

10, 25 ve 50 eşzamanlı sanal adayda, saniyede 1 ve 2 karede olay işleme gecikmesi. Her koşul 10 tekrar, her tekrar
5 dakika (toplam 60 koşu, yaklaşık 8 saat). Kararlar ve tanımlar: `docs/MIMARI-KARARLAR.md` K-55.

**Ölçüm günü adım adım: [`OLCUM-GUNU.md`](OLCUM-GUNU.md).** Aşağıdaki adımların hepsi `DENEY3-*.cmd` dosyalarına çift
tıklanarak yapılıyor; bu belge betiklerin ne yaptığını anlatıyor.

| Dosya | Ne yapar | Nerede çalışır |
|---|---|---|
| `hazirla.py` | Sanal adayların rızası ve kayıt fotoğrafı (bir kez); her koşunun sınavı | Locust bilgisayarı |
| `locustfile.py` | Tek koşu: sanal adaylar sınava girer, kare ve ses gönderir | Locust bilgisayarı |
| `kosu.py` | 60 koşuyu karışık sırada çalıştırır, kaldığı yerden sürer | Locust bilgisayarı |
| `kaynak_izle.py` | İşlemci ve bellek ölçümü | Sunucu |
| `sunucu-hazirlik.ps1` (`DENEY3-SUNUCU.cmd`, `DENEY3-ANALIZ.cmd`) | Docker'ı açar, ağı Özel yapar, denetler, `kaynak_izle.py`; analiz | Sunucu |
| `locust-hazirlik.ps1` (`DENEY3-KURULUM.cmd`, `DENEY3-OLCUM.cmd`) | Kurulum, sunucuyu ağda bulma, saat farkı, `hazirla.py`, deneme, `kosu.py` | Locust bilgisayarı |
| `analiz.py` | Gecikme, işlenemeyen kare, işlemci/bellek, Kruskal–Wallis, grafikler | Sunucudaki kişi (veritabanı portu yalnızca sunucunun kendisine açık, Y6) |

## Gerekenler

- **Sunucu:** Yağmur'un bilgisayarı, Docker Compose. Test donanımı kartta: 8 çekirdek, 16 GB bellek, GPU yok.
- **Locust bilgisayarı:** sunucudan ayrı, aynı yerel ağda. Python 3.11.
- **Ekip videoları:** ekip üyelerinin kendi çektiği 10 kısa video (hocanın onayı, 1 Aralık). D3'ün kayıt aracıyla
  senaryolu oturum olarak çekilir, olaylar videonun içinde olur. D3 gönüllü videoları kullanılmaz: gönüllülerin rıza
  metni (`docs/deney2/aydinlatma-ve-riza-v1.md`) yalnızca olay tespitinin doğruluğunu kapsıyor ve yüz şablonu
  çıkarılmayacağını söylüyor; Deney 3'te ise kayıt fotoğrafından yüz vektörü çıkarılıyor.
- **Video klasörü:** ekip videoları VeraCrypt kasasında `\deney3\` klasörüne konur; kasanın harfi önemli değil,
  `locust-hazirlik.ps1` bütün sürücülerde arar (aşağıdaki Python komutlarında yol elle verilir, örneklerde `E:\deney3`). D3 videolarıyla aynı
  klasöre konmaz; kodlar P90–P99, tek kod senaryo A, çift kod senaryo B (Dilan'ın kayıt rehberi). Betik klasördeki bütün videoları ada göre sıralı alır (`.mp4`, `.mkv`, `.webm`, `.avi`, `.mov`); D3 aracının
  verdiği adlar (`P07_senaryolu_A.mkv` gibi) değiştirilmeden kalabilir. Videolar repoya kopyalanmaz; betik yalnızca
  okuyup kareleri bellekte tutuyor.
- İki bilgisayarın saati NTP'ye bağlı (Windows: Ayarlar → Saat → "Şimdi eşitle").
- **Ağ:** iki bilgisayar aynı ev ya da okul modeminde; mümkünse sunucu kabloyla. Telefon hotspot'u kullanılmaz: 50
  adayda saniyede 2 kare onlarca Mbit/sn tutuyor ve hotspot gecikmeyi ölçüme katar. Windows'ta ağ profili **Özel**
  olmalı (Ayarlar → Ağ ve İnternet → Wi-Fi/Ethernet → ağın özellikleri → Özel ağ); güvenlik duvarı kuralları yalnızca
  Özel profilde açık.
- **Güç:** iki bilgisayar da prizde ve uykusu kapalı (koşular yaklaşık 8,5 saat). Windows Update yeniden başlatmasını
  deney süresince erteleyin.

## 1. Sunucu (bir kez)

`.env` dosyasında (önce yedek alın: `copy .env .env.deney3-yedek`):

```
Seed__LoadTestCandidates=50
VISION_WORKERS=4
VISION_ORT_THREADS=1
API_BIND=0.0.0.0
RateLimiting__AuthPerMinute=1000
Retention__Enabled=false
```

`API_BIND` ve `RateLimiting__AuthPerMinute` Y6'dan (K-60): API'nin 8080 portu varsayılan olarak yalnızca sunucunun
kendisine açık; Locust ayrı bilgisayardan geldiği için ağa açılıyor. Sanal adaylar tek IP'den giriş yaptığı için
kimlik doğrulama uçlarının IP başına sınırı (dakikada 30) deney süresince yükseltiliyor.

`Retention__Enabled=false`: deneyin sınavları 1 gün saklanıyor (K-55) ve saklama görevi API açıldıktan 1 dk sonra,
ardından günde bir çalışıyor. Koşular güne yayılırsa ya da analiz ertesi gün yapılırsa ilk koşuların olayları
silinir; görev ölçüm ve analiz bitene kadar kapalı kalır.

**Docker'ın kaynakları (kart: 8 çekirdek, 16 GB):** sunucuda daha fazla çekirdek varsa Docker Desktop (WSL 2)
`%USERPROFILE%\.wslconfig` ile sınırlanır, sonra `wsl --shutdown` ve Docker Desktop yeniden açılır:

```
[wsl2]
processors=8
memory=12GB
```

`docker info --format "{{.NCPU}} {{.MemTotal}}"` 8 çekirdek göstermeli. 16 GB'lık bilgisayarda Windows'a da bellek
kalması için Docker'a 12 GB veriliyor; raporda ölçüm ortamı bu değerlerle yazılır.

`docker compose up -d --build`. API açılışta `deney01…deney50@aiguard.local` hesaplarını açar (yalnızca
Development); günlükte "Deney 3 için 50 sanal aday açıldı" görünür. Şifreleri `.env`'deki `Seed__DefaultPassword`.

**Güvenlik duvarı ve saat sunucusu (yönetici PowerShell, bir kez):** Locust bilgisayarı API'ye 8080'den ulaşır ve
saat farkını sunucuya NTP sorusuyla ölçer (3. adım); Windows varsayılan olarak NTP sorusuna yanıt vermiyor.

```powershell
Set-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Services\W32Time\TimeProviders\NtpServer -Name Enabled -Value 1
Set-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Services\W32Time\Config -Name AnnounceFlags -Value 5
Set-Service w32time -StartupType Automatic; Start-Service w32time
w32tm /config /manualpeerlist:"time.windows.com,0x9" /syncfromflags:manual /reliable:yes /update
Restart-Service w32time; w32tm /resync /force
New-NetFirewallRule -DisplayName "AI-Guard Deney 3 API (TCP 8080)" -Direction Inbound -Action Allow -Protocol TCP `
  -LocalPort 8080 -Profile Private -RemoteAddress LocalSubnet
New-NetFirewallRule -DisplayName "AI-Guard Deney 3 NTP (UDP 123)" -Direction Inbound -Action Allow -Protocol UDP `
  -LocalPort 123 -Profile Private -RemoteAddress LocalSubnet
```

Denetim: sunucuda `w32tm /stripchart /computer:127.0.0.1 /samples:3 /dataonly` yanıt vermeli; Locust bilgisayarında
`curl.exe http://SUNUCU:8080/health` 200 dönmeli. `SUNUCU` sunucunun o ağdaki IPv4 adresi (`ipconfig`). Vision
dışarıya açılmaz (E1b); sanal adaylar yalnızca API'yle konuşur.

## 2. Locust bilgisayarı (bir kez)

```powershell
cd tests/load
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
$env:DENEY3_SIFRE = "<Seed__DefaultPassword>"   # komut satırına ve dosyaya yazılmaz
.venv\Scripts\python hazirla.py adaylar --api http://SUNUCU:8080 --videolar E:\deney3 --adaylar 50
```

Her aday kendi hesabıyla biyometrik rızayı verir, yönetici hesabı videonun ilk 10 sn'sinden bir kareyi kayıt
fotoğrafı olarak yükler. "tek ve net yüz bulunamadı" çıkarsa o videonun başı yüzü göstermiyordur; videoyu değiştirin.

Kısa bir deneme koşusu (planın ilk koşusu değil, ayrı bir klasöre):

```powershell
$sinav = .venv\Scripts\python hazirla.py sinav --api http://SUNUCU:8080 --adaylar 10 --ad "Deney 3 deneme"
.venv\Scripts\python -m locust -f locustfile.py --headless -u 10 -r 10 --run-time 5m --host http://SUNUCU:8080 `
  --sinav-id $sinav --kare-hizi 1 --videolar E:\deney3 --olcum-sn 60 --cikti sonuclar-deneme\k1
```

`sonuclar-deneme\k1\adaylar.csv`'de `hata` sütunu boş, `olcum.json`'da `hazir` 10 olmalı.

## 3. Saat farkı

Koşudan önce ve sonra Locust bilgisayarında (yönetici PowerShell gerekmez):

```powershell
w32tm /stripchart /computer:SUNUCU /samples:10 /dataonly
```

Çıkan değer sunucu saatinin Locust saatinden farkı (ör. `+00.0123456s` = +12 ms). Ortalamasını not edin; analizde
`--saat-farki-ms` olarak verilir. Fark birkaç yüz ms'yi geçiyorsa iki bilgisayarı da yeniden eşitleyin.

Windows saati eşitlemeler arasında kayıyor: Deney 3 gecesinde fark 8 saatte 145 → 55 → 100 ms oynadı, yani düşük
yükteki gecikme (~50 ms) kadar. Bu yüzden analiz `--saat-farki-kosu` ile her koşunun farkını kendi verisinden kestirir
(5. adım); ölçülen fark aramanın merkezi ve sağlaması olarak kalır.

## 4. Ölçüm

Sunucuda, deney boyunca açık (`docker` kipinde Python dışında paket gerekmez; Docker'sız kurulumda `--kip psutil` ve
`pip install psutil`):

```powershell
python tests/load/kaynak_izle.py --kip docker --cikti tests/load/sonuclar/kaynak.csv
```

Locust bilgisayarında:

```powershell
.venv\Scripts\python kosu.py --api http://SUNUCU:8080 --videolar E:\deney3 --sonuclar sonuclar
```

Yarıda kalırsa aynı komutu yeniden çalıştırın; `kosu.json`'u olan koşular atlanır. Tek koşuyu yeniden yapmak için
klasörünü silip `--sadece 07_a50_k2_t01` verin. Ölçüm sırasında iki bilgisayarda da başka iş yapmayın.

## 5. Analiz

Analiz sunucuda çalışır: PostgreSQL portu yalnızca sunucunun kendisine açık (Y6, K-60). Locust bilgisayarındaki
`sonuclar/` klasörünü sunucuya kopyalayın ve sunucudaki `kaynak.csv`'yi aynı yere koyun.

```powershell
$env:DENEY3_DB = "Host=127.0.0.1;Port=5432;Database=aiguard;Username=...;Password=..."
.venv\Scripts\python analiz.py --sonuclar sonuclar --kaynak sonuclar\kaynak.csv --saat-farki-ms 12 --saat-farki-kosu
```

`--saat-farki-kosu`: her koşuda, ölçülen farkın ±250 ms çevresinde, olayların en çoğunun kendi karesinin gönderim–yanıt
aralığına düştüğü fark bandı aranır ve ortası kullanılır (`saat_farkini_kestir`). Bandın üst ucunda en hızlı olayın
gecikmesi 0, alt ucunda en yavaşınki yanıt süresi; yarı genişliği düzeltmenin belirsizliği. Bayrak verilmezse
`--saat-farki-ms` bütün koşulara aynen uygulanır.

`sonuclar/analiz/` altında:

- `kosular.csv`: her koşunun kullanılan saat farkı ve uygun bandı (`saat_farki_ms`, `_alt_ms`, `_ust_ms`), gecikme ortalaması, medyanı ve p95'i, eşleşen ve ölçülebilir olay sayısı, işlenemeyen
  kare oranı (atlanan, reddedilen, analiz edilemeyen ayrı), kare yanıt süresi, bileşen başına işlemci ve bellek.
- `kosullar.csv`: koşul başına tekrarların ortalaması ve standart sapması, bütün olayların birleşik p95'i.
- `kruskal_wallis.csv`: gözlem birimi koşu; her kare hızında aday sayıları, her aday sayısında kare hızları, altı koşul.
- `gecikmeler.csv`: eşleşen her olay.
- `ozet.md` ve grafikler (`*.png`; koşu başına kestirimde `saat_farki.png` da): rapora (A7) aktarılacak tablolar.

`eslesen_olay`, `olculebilir_olay`'dan belirgin azsa saat farkı yanlış verilmiştir (koşu başına kestirimde de
azsa olaylar başka bir sebeple kareyle eşleşmiyor demektir). Deney 3'ün sonuçları: `docs/deney3/README.md`.

## 6. Deneyden sonra (sunucu)

Analiz çıktıları alındıktan sonra:

- `.env`'i yedekten geri yükleyin (`copy .env.deney3-yedek .env`) ve `docker compose up -d`. Saklama görevi yeniden
  açılır ve 1 dk içinde deneyin olaylarını ve kanıt karelerini siler (saklama 1 gün, K-55); API yine yalnızca bu
  bilgisayara açık, giriş sınırı dakikada 30.
- `%USERPROFILE%\.wslconfig`'i silip `wsl --shutdown`.
- Güvenlik duvarı kurallarını kaldırın: `Remove-NetFirewallRule -DisplayName "AI-Guard Deney 3*"` (yönetici).
- Güç ayarlarını eski hâline getirin: `powercfg /change standby-timeout-ac 5`, `powercfg /change monitor-timeout-ac 5`,
  `powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 1` ve `powercfg /setactive SCHEME_CURRENT`.

## Testler

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\ruff check .
```

Testler gerçek video kullanmıyor (sentetik video) ve API yerine sahte bir sunucuyla Locust'u gerçekten çalıştırıyor.
CI'da vision işinin sonunda çalışıyorlar.
