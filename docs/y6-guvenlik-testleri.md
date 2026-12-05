# Y6 · Güvenlik testleri ve OWASP Top 10 kontrolü

Sistemin bütün parçaları (api, web, vision, güvenlik ajanı, Docker Compose, CI) OWASP Top 10 (2021) kategorilerine göre incelendi. Kod elle okundu; bağımlılıklar, git geçmişi ve çalışan sistem araçlarla tarandı. Bulunan her açık aynı kartta düzeltildi ve testle doğrulandı. Kararlar: `docs/MIMARI-KARARLAR.md` K-60.

*Son güncelleme: 5 Aralık 2026 (Y6)*

## Özet

- **Kritik ya da yüksek riskli açık kalmadı.** OWASP ZAP aktif taraması düzeltmelerden sonra yüksek ve orta seviye bulgu vermiyor; bağımlılık taramalarında açıklı paket kalmadı; git geçmişinde gizli anahtar yok.
- **Düzeltilen 9 bulgu:**
  1. Kimlik doğrulama uçlarında IP başına hız sınırı yoktu (password spraying, hesabı bilerek kilitletme).
  2. SMTP ayarlı değilken davet ve şifre sıfırlama belirteci her ortamda günlüğe yazılıyordu.
  3. Gövde sınırını aşan istek 413 yerine 500 dönüyordu (ZAP: "Buffer Overflow").
  4. API yanıtlarında `nosniff` ve `Cross-Origin-Resource-Policy` başlıkları yoktu (nginx atlanırsa).
  5. PostgreSQL ve API portları aynı ağdaki herkese açıktı.
  6. CI belirtecinin yetkisi sınırlanmamıştı.
  7. vision'da açıklı Starlette (FastAPI 0.115.6 üzerinden).
  8. Test projelerinde açıklı .NET paketleri; npm geliştirme araçlarında iki açık.
  9. Web imajı desteği bitmiş Node 20 ve eski nginx dalıyla derleniyordu.
- **Kod incelemesinde açık bulunmayan güçlü yanlar:** varsayılan olarak giriş isteyen uçlar, her kayıtta sahiplik ve atanma kontrolü, parametreli SQL, imzalı kanıt bağlantıları, AES-GCM ile şifreli kanıt ve yüz vektörü, belirteçlerin yalnızca özetinin saklanması, sıkı CSP.
- **Kabul edilen riskler** (aşağıda): kurulum paketinin kod imzası yok, HTTPS kurumun ters vekilinde, ajanın anahtarları tek API sürecinin belleğinde (S-17).

## Yöntem

| Araç | Ne tarandı | Sonuç |
|---|---|---|
| Elle kod incelemesi | api, web, vision, ajan, Compose, nginx, CI; OWASP Top 10'un her kategorisi | Aşağıdaki tablo |
| `dotnet list package --vulnerable --include-transitive` | api (4 proje + 2 test), ajan (3 proje + 3 test) | Önce test projelerinde 3 açıklı paket; düzeltmeden sonra 12 projenin hiçbirinde yok |
| `npm audit` | web (üretim ve geliştirme bağımlılıkları) | Üretimde 0; geliştirmede 2 (`cross-spawn` kritik, `minimatch` düşük), düzeltmeden sonra 0 |
| `pip-audit` | vision `requirements.txt`, `requirements-deney.txt`, `requirements-export.txt` | `starlette` 0.41.3'te 14 kayıt; FastAPI 0.165.2 ile 0 |
| gitleaks | Bütün git geçmişi (191 commit) | 11 kayıt, hepsi test verisi ya da CI'a özel anahtar (yanlış alarm, `.gitleaksignore`); gerçek sızıntı yok |
| OWASP ZAP baseline | Web (nginx, pasif) | 65 kontrol geçti. Önce 2 düşük (COEP, CORP); düzeltmeden sonra yalnızca COEP (bilinçli, aşağıda) |
| OWASP ZAP API scan | API, Swagger tanımındaki bütün uçlar, yönetici belirteciyle aktif | Önce 1 orta + 4 düşük; düzeltmeden sonra 120 kontrol geçti, orta ve yüksek yok, 1 düşük (yalnızca Development'taki Swagger sayfasının içerik türü) |

ZAP taramaları Compose ağında, çalışan sisteme (Development, örnek veriyle) yapıldı. Aktif taramadan önce veritabanının yedeği alındı ve tarama bitince geri yüklendi.

## OWASP Top 10 (2021)

| # | Kategori | İncelenen | Durum |
|---|---|---|---|
| A01 | Erişim kontrolü | Bütün uçlar: varsayılan "giriş gerekli" (`FallbackPolicy`), rol politikaları; adayın her oturum ucunda `IsCandidateOfAsync`; değerlendiricinin yalnızca atandığı sınav (`ReviewRules.CanReadExamAsync`/`CanWriteExamAsync`); bildirimler kullanıcıya özel; girişsiz kanıt ucu HMAC imzalı ve 5 dk geçerli; SignalR hub'ı rol politikalı; ajan uçları kodla (256 bit) ve HMAC'le korunuyor; web'de dış adrese yönlendirme yok | Açık bulunmadı |
| A02 | Kriptografik hatalar | Şifreler PBKDF2 (ASP.NET Identity); yenileme, davet ve sıfırlama belirteçleri yalnızca SHA-256 özetiyle; JWT HS256, ≥256 bit anahtar, issuer/audience/süre doğrulanıyor, saat toleransı 30 sn; kanıt kareleri ve yüz vektörleri AES-GCM (dosya adı bağlamda); ajan anahtarı veritabanına yazılmıyor (S-3); anahtarlar ortam değişkeninden, kodda yok | Düzeltildi: belirtecin günlüğe yazılması (bkz. A09). Kabul: HTTPS kurumun ters vekilinde |
| A03 | Enjeksiyon | Tek ham SQL parametreli (`ExecuteSqlInterpolatedAsync`); web'de `dangerouslySetInnerHTML`/`innerHTML` yok, yönetici metinleri düz metin; e-postada HTML kodlama; CSV'de formül enjeksiyonu koruması; kanıt deposunda dosya adı sunucuda üretiliyor ve biçimi denetleniyor (yol aşımı yok); vision'da `eval`, `subprocess`, `pickle`, `yaml.load` yok | Açık bulunmadı |
| A04 | Güvensiz tasarım | Hesap kilidi (5 deneme, 15 dk); zamanlama saldırısına karşı var olmayan kullanıcıda da şifre karşılaştırması; sıfırlama ve davet tekrar gönderme bekleme süresi; kamera karesine hız sınırı; gövde boyutu sınırları | Düzeltildi: IP başına hız sınırı yoktu |
| A05 | Güvenlik yapılandırması | nginx: CSP, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy, COOP, `server_tokens off`; Swagger yalnızca Development; container'lar root değil; vision yalnızca iç ağda; hata yanıtlarında yığın izi yok | Düzeltildi: Postgres ve API portları, eksik CORP/nosniff, 413 yerine 500 |
| A06 | Açıklı bileşenler | NuGet, npm, PyPI taramaları; Docker temel imajları | Düzeltildi: Starlette, test paketleri, npm araçları, Node 20, nginx 1.27 |
| A07 | Kimlik doğrulama hataları | Kısa ömürlü erişim belirteci (15 dk), yenileme belirteci döndürme ve yeniden kullanımda bütün belirteçlerin iptali; şifre değişince ve sıfırlanınca iptal; pasif kullanıcının belirteci bir sonraki istekte reddediliyor; belirteç `sessionStorage`'da; kendi kendine kayıt yok | Düzeltildi: hız sınırı (A04 ile aynı) |
| A08 | Yazılım ve veri bütünlüğü | Ajan sinyalleri HMAC'li, nonce ve zaman kontrollü; JSON dışında serileştirme yok; bağımlılık sürümleri sabit, kilit dosyaları repoda | Düzeltildi: CI belirteci salt okunur. Kabul: kurulum paketi kod imzasız |
| A09 | Günlük ve izleme | Denetim kaydı (giriş, rıza, fotoğraf, karar, rapor, yetkisiz istekler 401/403); günlüklerde şifre, belirteç, anahtar yok; ajan süreç listesini göndermiyor | Düzeltildi: SMTP'siz ortamda belirteç günlüğe yazılıyordu; hız sınırı aşımı artık günlükte |
| A10 | SSRF | Sunucu kullanıcı girdisinden adres çağırmıyor; vision adresi yapılandırmadan; yöneticinin girdiği ajan indirme adresi yalnızca gösteriliyor (https zorunlu) | Açık bulunmadı |

## Bulunan ve düzeltilenler

### 1. Kimlik doğrulama uçlarında hız sınırı (A04, A07)

- **Bulunan:** Hesap kilidi hesap başına; IP başına sınır yoktu. Saldırgan aynı şifreyi çok sayıda hesapta deneyebiliyor (password spraying) ya da bir adayın hesabını sınav sırasında 5 yanlış denemeyle bilerek kilitleyebiliyordu.
- **Düzeltme:** `RateLimitingSetup` (ASP.NET Core rate limiter, IP başına token bucket).
  - Giriş, yenileme, davet, sıfırlama ve şifre değiştirme: dakikada 30.
  - "Şifremi unuttum": dakikada 5.
  - Aşılınca 429, `Retry-After` başlığı ve Türkçe/İngilizce mesaj; günlükte uyarı.
- **Tasarım notu:** Sınav salonunda adaylar aynı dış IP'den gelebilir; sınır geniş tutuldu ve `RateLimiting` ayarıyla değiştirilebilir. IP, yalnızca güvenilen nginx'ten gelen `X-Forwarded-For`'dan (K-16). Ajanın sinyal ucu sınırlanmadı.
- **Test:** `AuthRateLimitTests` (3 test): farklı hesaplara deneme de sınırlanıyor; e-posta ucunun ayrı ve daha sıkı kovası; İngilizce mesaj.

### 2. Belirtecin günlüğe yazılması (A09, A02)

- **Bulunan:** `SMTP_HOST` tanımlı değilse davet ve şifre sıfırlama bağlantısı, belirteçle birlikte ortamdan bağımsız günlüğe yazılıyordu. Gerçek kurulumda SMTP unutulursa günlüğü okuyan biri başkasının şifresini belirleyebilirdi.
- **Düzeltme:** `LoggingEmailSender` bağlantıyı yalnızca Development'ta yazıyor; başka ortamda "e-posta gönderilemedi, SMTP_HOST tanımlı değil" uyarısı, belirteçsiz.
- **Test:** `LoggingEmailSenderTests` (3 test).

### 3. Gövde sınırını aşan istek 500 dönüyordu (A05)

- **Bulunan:** ZAP aktif taraması `/api/agent/pair` ve `/api/auth/logout`'a uzun değer gönderince 500 aldı ("Buffer Overflow", orta). Elle denendi: giriş, yenileme, davet ve sıfırlama uçlarında da aynı. Gerçek bir taşma yok; `[RequestSizeLimit]` isteği doğru reddediyordu, ama Kestrel'in `BadHttpRequestException`'ı ele alınmadığı için yanıt 500 oluyor ve her istek günlüğe hata olarak düşüyordu.
- **Düzeltme:** `BadRequestExceptionHandler`: istek hatası kendi koduyla (413 "İstek gövdesi çok büyük.") dönüyor, günlüğe bilgi olarak düşüyor.
- **Doğrulama:** Docker'daki API'ye 3000 karakterlik gövde: önce 500, sonra 413. Test: `SecurityHardeningTests`.

### 4. API yanıtlarında güvenlik başlıkları (A05)

- **Bulunan:** ZAP: API'nin kendi yanıtlarında `X-Content-Type-Options` ve `Cross-Origin-Resource-Policy` yok; web'de CORP yok. nginx üzerinden gelen yanıtlarda nosniff vardı, ama API'ye doğrudan erişilirse yoktu.
- **Düzeltme:** API her yanıta `nosniff` ve `Cross-Origin-Resource-Policy: same-origin` ekliyor; nginx bütün yanıtlara CORP ekliyor ve API'nin başlıklarını gizleyip tek kopya bırakıyor.
- **Bilinçli olarak eklenmeyen:** `Cross-Origin-Embedder-Policy`. Yalnızca `SharedArrayBuffer` gibi özellikler için gerekli; ajana (`127.0.0.1:47321`) giden istekleri ve kamera akışını bozma riski var. ZAP bunu düşük uyarı olarak gösteriyor.
- **Test:** `SecurityHardeningTests`; nginx yapılandırması `nginx -t` ile ve çalışan sistemde `curl -I` ile doğrulandı.

### 5. PostgreSQL ve API portları (A05)

- **Bulunan:** Compose, 5432 ve 8080'i bütün ağ arayüzlerine açıyordu. Aynı Wi-Fi'daki biri veritabanına bağlanmayı deneyebilir ya da nginx'i (güvenlik başlıkları, gerçek IP) atlayarak API'ye doğrudan gidebilirdi.
- **Düzeltme:** İki port varsayılan olarak `127.0.0.1`'e bağlı. Sanal makine denemesinde konuk ajanı ana bilgisayarın ağ adresinden API'ye gidecekse `.env`'de `API_BIND=0.0.0.0` (Y5, Y7b). Web (5173) dışarıya açık tek giriş olarak kaldı.
- **Test:** `tests/compose`'a `test_postgres_and_api_are_published_only_on_this_computer`.

### 6. CI belirtecinin yetkisi (A08)

- **Bulunan:** İş akışında `permissions` yoktu; GitHub'ın verdiği belirteç repo ayarına göre yazma yetkili olabilir.
- **Düzeltme:** `permissions: contents: read`. Kontroller repoya yazmıyor.

### 7–9. Açıklı bağımlılıklar ve eski imajlar (A06)

| Yer | Önce | Sonra | Kayıt |
|---|---|---|---|
| vision | `fastapi` 0.115.6 → `starlette` 0.41.3 | `fastapi` 0.165.2 → `starlette` 1.10.0 | PYSEC-2026-161, -248, -249, -1941, -1942, -2280, -2281 |
| api ve ajan test projeleri | `System.Net.Http` 4.3.0, `System.Text.RegularExpressions` 4.3.0 (dolaylı) | 4.3.4, 4.3.1 (sabitlendi) | GHSA-7jgj-8wvc-jh57, GHSA-cmhx-cq75-c4mj |
| api entegrasyon testleri | `SignalR.Client`, `Mvc.Testing` 8.0.11 | 8.0.34 | GHSA-334f-vvp4-7g6p |
| web (geliştirme araçları) | `cross-spawn` 7.0.x, `minimatch` 11.0.x | `npm audit fix` | Kritik (Windows'ta komut enjeksiyonu), düşük |
| web imajı | `node:20-alpine`, `nginx:1.27-alpine` | `node:24-alpine` (CI ile aynı), `nginx:1.30-alpine` | Node 20'nin desteği Nisan 2026'da bitti |

Bütün testler yeni sürümlerle geçti: vision 516, web 215, api birim 513 ve entegrasyon 342, ajan 193.

## Kabul edilen riskler ve sınırlılıklar

- **HTTPS:** Compose'daki nginx HTTP sunuyor; TLS kurumun ters vekilinde sonlandırılmalı ve orada HSTS açılmalı. Ajan https dışındaki sunucu adresini zaten reddediyor (yalnızca localhost'a izin var).
- **Kurulum paketinin kod imzası yok:** Windows'ta SmartScreen, Mac'te Gatekeeper uyarısı çıkıyor (Y7a, Y7b). Gerçek kurulumda kod imzalama sertifikası gerekir.
- **Ajan anahtarları tek API sürecinin belleğinde (S-17):** API yeniden başlarsa sinyaller reddedilir, `AGENT_SIGNAL_LOST` yazılır ve ajan yeniden eşleşir. Tek örnekle çalışan proje için kabul.
- **Aynı ağdan giren adaylar aynı kovayı paylaşıyor:** Hız sınırı IP başına. Gerçek bir sınavda aynı kampüs ağından (aynı NAT IP'si) giren adaylar dakikada 30 girişlik tek kovayı kullanır; kalabalık bir sınıfta dar gelebilir. `.env`'de `RateLimiting__AuthPerMinute` aday sayısına göre artırılmalı. `change-password` girişli bir uç olsa da aynı IP kovasını kullanıyor.
- **Hesabı bilerek kilitletme tamamen önlenmiyor:** Hız sınırı denemeyi yavaşlatıyor; aynı hesaba dakikada 5 deneme hâlâ mümkün ve kilit 15 dk. Sınav sırasında kilitlenen aday yönetici tarafından açılabilir (şifre sıfırlama kilidi kaldırıyor).
- **Şifre kuralı en az 8 karakter;** sızmış şifre listesi denetimi ve çok faktörlü doğrulama yok. Kartta yok.
- **GitHub Actions sürüm etiketiyle (`@v4`) bağlanıyor, commit özetiyle değil.** Resmî `actions/*` eylemleri; yetki salt okunur.
- **Ajanın süreç adı değiştirilerek atlatılması:** Yasaklı uygulama süreç adıyla tanınıyor (K-22). Ajan tek başına kanıt değil; kamera, ses ve tarayıcı olaylarıyla birlikte, son kararı insan veriyor.

## Gerçek kurulum için kontrol listesi

- `ASPNETCORE_ENVIRONMENT=Production` (Compose varsayılanı Development: Swagger açık ve örnek kullanıcılar bilinen şifreyle yükleniyor, K-06).
- `JWT_SECRET`, `EVIDENCE_ENCRYPTION_KEY`, `VISION_SERVICE_KEY`, `POSTGRES_PASSWORD`, `APP_DB_PASSWORD` rastgele ve `.env.example`'dakilerden farklı.
- `SMTP_*` ayarlı (yoksa davet ve sıfırlama e-postası gitmez).
- TLS ters vekilde, HSTS açık; `Web__BaseUrl` https.
- `API_BIND` boş (127.0.0.1); veritabanı portu dışarıya açılmıyor.
- Ajan paketi kurumun https sunucu adresiyle üretiliyor (`publish-windows.ps1 -ApiBaseUrl https://...`).
- Sınav salonu tek dış IP'den çıkıyorsa `.env`'de `RateLimiting__AuthPerMinute` aday sayısına göre artırılmalı.
- Deney 3 (A6) yük testi için `API_BIND=0.0.0.0` ve `RateLimiting__AuthPerMinute=1000` (`tests/load/README.md`); deneyden sonra geri alınmalı.

## Tekrar çalıştırma

```bash
# Bağımlılıklar
dotnet list api/src/AIGuard.Api/AIGuard.Api.csproj package --vulnerable --include-transitive   # api altındaki her proje için
dotnet list agent/AIGuard.Agent.sln package --vulnerable --include-transitive
(cd web && npm audit)
pip-audit -r vision/requirements.txt

# Git geçmişinde gizli anahtar
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest git /repo

# Çalışan sisteme ZAP (docker compose --env-file .env up -d sonrası; aktif taramadan önce veritabanı yedeği alın)
docker run --rm --network aiguard_backend -v "$PWD/zap:/zap/wrk" ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t http://web:80 -r web.html
docker run --rm --network aiguard_backend -v "$PWD/zap:/zap/wrk" ghcr.io/zaproxy/zaproxy:stable \
  zap-api-scan.py -t http://api:8080/swagger/v1/swagger.json -f openapi -r api.html \
  -z "-config replacer.full_list(0).matchtype=REQ_HEADER -config replacer.full_list(0).matchstr=Authorization -config replacer.full_list(0).replacement=Bearer <yönetici belirteci> -config replacer.full_list(0).enabled=true"
```

ZAP raporları repoya eklenmedi; ekiple `Y6-kanit` klasöründe paylaşılıyor.
