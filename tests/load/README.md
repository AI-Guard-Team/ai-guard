# Deney 3: olay işleme gecikmesi (A6, H3)

10, 25 ve 50 eşzamanlı sanal adayda, saniyede 1 ve 2 karede olay işleme gecikmesi. Her koşul 10 tekrar, her tekrar
5 dakika (toplam 60 koşu, yaklaşık 8 saat). Kararlar ve tanımlar: `docs/MIMARI-KARARLAR.md` K-55.

| Dosya | Ne yapar | Nerede çalışır |
|---|---|---|
| `hazirla.py` | Sanal adayların rızası ve kayıt fotoğrafı (bir kez); her koşunun sınavı | Locust bilgisayarı |
| `locustfile.py` | Tek koşu: sanal adaylar sınava girer, kare ve ses gönderir | Locust bilgisayarı |
| `kosu.py` | 60 koşuyu karışık sırada çalıştırır, kaldığı yerden sürer | Locust bilgisayarı |
| `kaynak_izle.py` | İşlemci ve bellek ölçümü | Sunucu |
| `analiz.py` | Gecikme, işlenemeyen kare, işlemci/bellek, Kruskal–Wallis, grafikler | Sunucudaki kişi (veritabanı portu yalnızca sunucunun kendisine açık, Y6) |

## Gerekenler

- **Sunucu:** Yağmur'un bilgisayarı, Docker Compose. Test donanımı kartta: 8 çekirdek, 16 GB bellek, GPU yok.
- **Locust bilgisayarı:** sunucudan ayrı, aynı yerel ağda. Python 3.11.
- **Ekip videoları:** ekip üyelerinin kendi çektiği 10 kısa video (hocanın onayı, 1 Aralık). D3'ün kayıt aracıyla
  senaryolu oturum olarak çekilir, olaylar videonun içinde olur. D3 gönüllü videoları kullanılmaz: gönüllülerin rıza
  metni (`docs/deney2/aydinlatma-ve-riza-v1.md`) yalnızca olay tespitinin doğruluğunu kapsıyor ve yüz şablonu
  çıkarılmayacağını söylüyor; Deney 3'te ise kayıt fotoğrafından yüz vektörü çıkarılıyor.
- **Video klasörü:** ekip videoları VeraCrypt kasasında ayrı bir klasöre konur (ör. `E:\deney3\`), D3 videolarıyla aynı
  klasöre konmaz; kodlar P90–P99, tek kod senaryo A, çift kod senaryo B (Dilan'ın kayıt rehberi). Betik klasördeki bütün videoları ada göre sıralı alır (`.mp4`, `.mkv`, `.webm`, `.avi`, `.mov`); D3 aracının
  verdiği adlar (`P07_senaryolu_A.mkv` gibi) değiştirilmeden kalabilir. Videolar repoya kopyalanmaz; betik yalnızca
  okuyup kareleri bellekte tutuyor.
- İki bilgisayarın saati NTP'ye bağlı (Windows: Ayarlar → Saat → "Şimdi eşitle").

## 1. Sunucu (bir kez)

`.env` dosyasında:

```
Seed__LoadTestCandidates=50
VISION_WORKERS=4
VISION_ORT_THREADS=1
API_BIND=0.0.0.0
RateLimiting__AuthPerMinute=1000
```

Son iki satır Y6'dan (K-60): API'nin 8080 portu varsayılan olarak yalnızca sunucunun kendisine açık; Locust ayrı
bilgisayardan geldiği için ağa açılıyor. Sanal adaylar tek IP'den giriş yaptığı için kimlik doğrulama uçlarının
IP başına sınırı (dakikada 30) deney süresince yükseltiliyor. Deneyden sonra iki satırı silin.

`docker compose up -d --build`. API açılışta `deney01…deney50@aiguard.local` hesaplarını açar (yalnızca
Development); günlükte "Deney 3 için 50 sanal aday açıldı" görünür. Şifreleri `.env`'deki `Seed__DefaultPassword`.

Locust bilgisayarının API'ye ulaşabilmesi için sunucunun güvenlik duvarında 8080 açık olmalı. Vision dışarıya
açılmaz (E1b); sanal adaylar yalnızca API'yle konuşur.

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
$env:DENEY3_DB = "Host=localhost;Port=5432;Database=aiguard;Username=...;Password=..."
.venv\Scripts\python analiz.py --sonuclar sonuclar --kaynak sonuclar\kaynak.csv --saat-farki-ms 12
```

`sonuclar/analiz/` altında:

- `kosular.csv`: her koşunun gecikme ortalaması, medyanı ve p95'i, eşleşen ve ölçülebilir olay sayısı, işlenemeyen
  kare oranı (atlanan, reddedilen, analiz edilemeyen ayrı), kare yanıt süresi, bileşen başına işlemci ve bellek.
- `kosullar.csv`: koşul başına tekrarların ortalaması ve standart sapması, bütün olayların birleşik p95'i.
- `kruskal_wallis.csv`: gözlem birimi koşu; her kare hızında aday sayıları, her aday sayısında kare hızları, altı koşul.
- `gecikmeler.csv`: eşleşen her olay.
- `ozet.md` ve grafikler (`*.png`): rapora (A7) aktarılacak tablolar.

`eslesen_olay`, `olculebilir_olay`'dan belirgin azsa saat farkı yanlış verilmiştir.

## Testler

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\ruff check .
```

Testler gerçek video kullanmıyor (sentetik video) ve API yerine sahte bir sunucuyla Locust'u gerçekten çalıştırıyor.
CI'da vision işinin sonunda çalışıyorlar.
