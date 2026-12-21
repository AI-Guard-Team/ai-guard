# Arka Uç Mimari Kararları

Bu belgede `api/` tarafında aldığımız tasarım kararlarını ve gerekçelerini topluyoruz. Amaç, bir karta başlayan herkesin aynı kurallarla ilerlemesi ve "bu neden böyle yapılmış?" sorusunun cevabını tek yerde bulabilmesi.

Bir kararı değiştirmek gerekirse önce ekipte konuşalım, sonra belgeyi ve kodu aynı PR'da güncelleyelim. Yeni karar eklerken sıradaki numarayı kullanın; eski numaraları değiştirmeyin, çünkü kod yorumlarında bu numaralara atıf var.

*Son güncelleme: 18 Aralık 2026 (arka uç akış denetimi, K-62)*

---

## Özet

| Konu | Kural |
|---|---|
| Kaynak belgeler | Güncel GAB, Talimat ve imzalı Öneri Formu (20.10.2026) ile Trello kartları; adlarda kartlar esas (K-01) |
| Sürümler | .NET 8 (`api/global.json`), EF Core 8.0.11, Npgsql 8.0.11 |
| Katmanlar | Api → Application → Domain, Infrastructure → Application + Domain (K-14) |
| Veri erişimi | Servisler `IAppDbContext` kullanır; ayrı repository sınıfı yok (K-14) |
| Kimlikler | Tüm tablolarda `Guid` (K-02) |
| Adlandırma | Tablo ve sütunlar snake_case (K-03) |
| Enum'lar | Veritabanında metin; yalnızca `SessionFlags` sayı (K-04) |
| Ortak adlar | `EventType` ve `SessionState` kartlardaki yazımla aynı (K-05) |
| Zaman | Her yerde UTC `DateTimeOffset`; iş kuralına giren zamanlar `TimeProvider` ile (K-15) |
| Gizli değerler | Belirteçler özet, anahtar ve vektörler şifreli (K-08) |
| Şifre | Yalnızca `IPasswordHasher` üzerinden (K-06) |
| Denetim kaydı | Yalnızca ekleme (K-10) |
| Örnek veri | Göçte değil, Development'ta açılışta (K-06) |
| Göçler | Otomatik uygulanmaz, `dotnet ef database update` ile (K-07) |
| Testler | Birim testleri veritabanısız; entegrasyon testleri gerçek PostgreSQL ile (K-09) |
| Olay kaynağı | Sunucu belirliyor; tarayıcı yalnızca 5 tarayıcı olayını gönderebiliyor (K-16) |
| Risk skoru | Olaylardan saf fonksiyonla hesaplanıyor; ağırlıklar `riskconfig.json`'da (K-17) |
| Aynı oturuma eşzamanlı yazma | Oturum satırı kilitleniyor (`LockExamSessionAsync`) (K-18) |
| Tarayıcı–ajan eşleştirme | Tek kullanımlık kod yalnızca 127.0.0.1 üzerinden ajana gidiyor; ajan kodu TLS ile sunucuya iletiyor (K-19) |
| Kimlik doğrulama | 15 dk JWT + tek kullanımlık yenileme belirteci; **her uç varsayılan olarak giriş istiyor**, açık uçlar `[AllowAnonymous]` (K-20) |
| Oturum uçları | Aday yalnızca kendi oturumuna erişir (`SessionAccessService.IsCandidateOfAsync`); başkasının oturumuna 404 (K-20) |
| Ajan sinyali | HMAC-SHA256 imzalı, ±30 sn, tek kullanımlık nonce; anahtar API belleğinde, veritabanında özeti (K-21) |
| Cihaz göstergeleri | `{ type, name, detail }`, yalnızca eşleşenler; ilk görüldüğünde olay; hipervizör yalnızca bilgi (K-22) |
| Ajansız / göstergeli devam | Gerekçe oturuma, işlem denetim kaydına; `Flags += NoAgent` / `Indicated`; ajan çalışırken ajansız devam yok (K-25) |
| Sınav yönetimi | Doğru seçenek yalnızca Admin'e; oturum başlamış sınav kilitli (409); başlatma kuralı `ExamRules.CanStart` (K-23) |
| Oturum durumu | Yalnızca `session.TransitionTo(...)`; tablo dışı geçiş 409. Süre ve hak `InProgress`'e geçişte başlar (K-24) |
| Şifreleme | Tek sınıf (`IFieldEncryptor`), AES-256-GCM, kayda bağlı bağlam; kanıt kareleri şifreli dosyada (K-26) |
| Biyometrik akış | Fotoğraf saklanmıyor; geçti/kaldı kararı görüntü servisinde, durum geçişleri E4'ten; başarısız deneme olay ve kanıt karesiyle (K-27). Rızayı aday verir, vesikalığı yönetici yükler (K-54) |
| Görüntü/ses modelleri | Model listesi GAB 3.3.5 ile aynı; ArcFace, MiniFASNet (V2 + V1SE), YOLO11n ve Silero VAD ONNX olarak onnxruntime ile, yüz noktaları MediaPipe'tan; torch ve ultralytics serviste yok (K-28) |
| Yüz doğrulama kararı | Herhangi bir karede 2+ yüz `MULTIPLE_FACES`, kullanılabilir kare yarıdan azsa `NO_FACE`, skorlar kullanılabilir karelerin ortalaması; eşikler `config.yaml`'da: benzerlik 0,164 (LFW, FAR %1), canlılık 0,5; görüntü 5 MiB / kare 1 MiB, kenar en fazla 6000 px (K-29) |
| İnceleme ve rapor | Atanmış değerlendirici okur ve karar verir, Admin yalnızca okur; karar yalnızca işaretli tamamlanmış oturumda ve bir kez; yanlış alarm olayı silmez, skordan çıkarır; kanıt karesi 5 dakikalık imzalı bağlantıyla; işaretli oturum bitince SignalR bildirimi (K-31) |
| Şifre sıfırlama | Bağlantı 30 dk, tek kullanımlık, özeti saklanıyor; istek her durumda 202 (e-posta sızmıyor); aynı hesaba 2 dk'da en fazla bir e-posta; sıfırlama kilidi kaldırıp bütün oturumları kapatıyor (K-33) |
| Önyüz tasarımı | Renk, yazı, boşluk tek dosyada (`web/src/styles/theme.css`); bileşen stili bileşenin yanında; yazı tipleri pakette; nginx'te CSP ve güvenlik başlıkları; sayfalar tembel yükleniyor; yetkisiz rol 403 görüyor (K-35) |
| Aday akışı ekranları | Sihirbaz sırası rıza → ajan → hazırlık → kimlik; süre kimlik doğrulanınca başladığı için kurallar ondan önce. Rıza metni ve sürümü sunucudan (K-37) |
| Sınav ekranı | Yan menüsüz; mantık `useExamSession`'da, ekran bileşenleri yalnızca çizer; çevrimdışıyken cevaplama sürer, bekleyen sayısı görünür; "daha sonra dön" yalnızca istemcide (K-38) |
| Aday ekranı verisi | Sınav listesi adaya kendi son oturumunu (`mySession`) da dönüyor; `GET /api/me/biometric` yalnızca şablon var mı, ne zaman, hangi rıza sürümüyle (K-36) |
| Veri koruma | Saklama süresi dolan kanıt, olay ve yüz vektörü günlük görevle siliniyor (sonuç ve karar kalıyor); denetim kaydı ve rıza metinleri veritabanı tetikleyicisiyle değiştirilemez; uçlar GAB erişim matrisinden policy kullanıyor; rıza metinleri sürümlü tabloda; aday raporu Excel ve PDF olarak iniyor (K-32) |
| Kamera olayları | Kurallar API'de, bölüm bitince süresiyle tek kayıt; bakış serisinde 1–2 yüz kaybı seriyi sürdürür ama sayılmaz; telefon 3 sn, kimlik 60 sn; MONITORING_GAP tek bölüm, INVALID_IMAGE boşluk değil (K-45) |
| Ses olayları | SPEECH art arda 2 konuşma parçasıyla, bitince süresiyle tek kayıt; ses MONITORING_GAP'i kameradan ayrı (`component`); kareler gelirken 10 sn ses gelmezse MONITORING_GAP (S-24); INVALID_AUDIO boşluk değil (K-52) |
| Deney 3 (H3) | Sanal aday gerçek akıştan geçiyor (Locust); gecikme koşulu bitiren karenin gönderiminden `received_at`'e; gözlem birimi koşu, Kruskal–Wallis; sanal adaylar yalnızca Development'ta `Seed:LoadTestCandidates` ile (K-55) |
| Arayüz dili | Türkçe ve İngilizce; metinler kullanıldıkları dosyanın yanında iki dilde, tercih tarayıcıda; sunucu metinleri isteğin dilinde (K-46, K-48) |
| Giriş ve koyu tema | Giriş panelinde dönen, parlayan halkalar (Şeyma'nın S1 tasarımı); koyu temada yan menü sayfayla aynı ailede, kontrastlar AA (K-47) |
| Deney 2 kayıtları | Kamera + mikrofon tek PyAV girdisi, aygıt damgalarıyla MKV (H.264 + PCM); senaryo kurallardan üretiliyor, B = A'nın tersi, tek kimlik A; ekranda rıza, repo dışına yazım; etiket session_id,event_type,start_sec,end_sec (K-56) |
| Deney 2 ikinci etiketleme | İki kişi bağımsız `_etiket_1/_2.csv`; `compare_labels` D7 kuralıyla (±2 sn örtüşme) eşleştirir, uyum ve 1 sn'lik dilimlerde kappa verir; oturumların %30'u; uzlaşılan dosya `_etiket.csv` (K-57) |
| Deney 1 değerlendirmesi | Servisin fonksiyonları aynı süreçte (eşdeğerlik testi), eşik `config.yaml`'dan; yakalanamayanlar ISO tarzı (birincil) ve sistem düzeyinde (ikincil); APCER_max kartın üç grubundan, ACER boş grupta tanımsız; Normal–Dark 2×2 (Yates, gerekirse Fisher); H1 iki kısımlı ve yönlü; CelebA-Spoof resmî kaynaktan, repo dışında (K-58) |
| Deney 2 analizi | Kayıt tarayıcıdaki gibi ölçülüyor (saniyede bir JPEG kare, 1 sn'lik WebM/Opus), servisin fonksiyonları aynı süreçte; olayları API'nin gerçek C# kuralları üretiyor (`AIGuard.Deney2Replay`, veritabanısız); eşleştirme `compare_labels` ile; SPEECH bölünmesi ve fısıltı ayrı; recall/precision senaryolu, saatlik yanlış alarm temiz oturumlardan; repoya yalnızca toplu tablo (K-61) |
| Akış denetimi | Biyometrik rıza ve fotoğraf yükleme kullanıcı kilidiyle sırada; şifre değiştirmede hesap kilidi; sıfırlama e-postası yanıtı bekletmiyor; girişsiz retler IP ve uç başına dakikada bir kayda giriyor; nginx gövde sınırı 6 MB; açıklı paket sabitlendi; şifre değişince eski erişim belirteci de geçersiz (güvenlik damgası); rıza geri alınınca eşleştirme ve doğrulama adımındaki oturum da iptal (K-62) |

---

## K-01 · Kaynak belgeler

Geçerli belgeler şunlar:

- Gereksinim Analiz Belgesi (GAB)
- Geliştirme Talimatı (YM491-INST-001, revizyon tarihi 20.10.2026)
- İmzalı Proje Öneri Formu (20.10.2026)
- Trello kartları

Hepsinde kapsam aynı:

- Canlı gözetmen yok; değerlendirici (`Reviewer`) riskli ve işaretli oturumları sınav bitince inceliyor.
- Aday biyometrik açık rıza veriyor, kayıt fotoğrafını (vesikalık) yönetici yüklüyor (K-54; önceden aday yüklüyordu).
- Güvenlik ajanı Windows ve macOS'ta çalışıyor.
- Sınavlar gün aralıklı erişim penceresinde, aday başına tek oturum hakkıyla yapılıyor.

Uç, olay türü ve durum adlarında Trello kartlarındaki ortak adlar esas. GAB'daki Türkçe durum adlarının karşılıkları:

| GAB | Kod (`SessionState`) |
|---|---|
| Rıza Bekliyor | `ConsentPending` |
| Ajan Eşleştirme | `AgentPairing` |
| Kimlik Doğrulama | `IdentityVerification` |
| Sürüyor | `InProgress` |
| İzin Bekliyor | `PermissionPending` |
| Bağlantı Kesik | `Disconnected` |
| Tamamlandı | `Completed` |
| İptal | `Cancelled` |
| Karara Bağlandı | `Decided` |

Daha önce dolaşan eski sürümlerde (GAB 1.0 ve 24.10.2026 tarihli öneri formu) canlı gözetmen paneli, kimlik kartıyla referans onayı ve yalnızca Windows ajanı vardı. Bu sürümler artık geçerli değil.

---

## K-02 · Kimlikler Guid

Tüm varlıklar `Domain/Common/Entity` sınıfından türüyor ve `Guid Id` taşıyor.

Kimlikler URL'lerde görünüyor (`/api/sessions/{id}`). Ardışık sayı kullansaydık başka oturumların kimliklerini tahmin etmek kolaylaşırdı. Yine de Guid tek başına koruma sayılmaz; her uç rol ve sahiplik kontrolünü kendisi yapmalı (ör. değerlendirici yalnızca atandığı sınavı görür).

---

## K-03 · snake_case adlandırma

`EFCore.NamingConventions` paketiyle tablo, sütun, indeks ve kısıt adları snake_case oluşuyor (`exam_sessions.candidate_id`). PostgreSQL büyük harfli adlar için tırnak istediğinden, psql veya analiz betiklerinde (A6, D7) SQL yazmak böyle daha rahat.

Ham SQL ve `HasCheckConstraint` içinde de snake_case ad yazmak gerekiyor (`duration_minutes > 0`).

---

## K-04 · Enum'lar metin olarak saklanıyor

`AppDbContext.ConfigureConventions` içinde tüm enum'lar `varchar` olarak eşleniyor. Böylece veritabanında `state = 'InProgress'` görüyoruz ve enum'a araya yeni bir üye eklemek eski kayıtları bozmuyor.

`SessionFlags` istisna: birden fazla bayrak aynı anda olabildiği için (`Risky | NoAgent`) sayı olarak tutuluyor ve `(flags & 1) <> 0` gibi sorgulanıyor.

Dikkat edilmesi gerekenler:

- Bir enum üyesinin adını değiştirmek veri göçü gerektirir.
- `SessionFlags`'e yeni değer eklerken yeni bir bit kullanın (16, 32…); mevcut değerler değişmemeli.
- Yeni bir enum eklerseniz `ConfigureConventions`'a da ekleyin. Unutulursa `ModelSecurityTests` hata verir.

---

## K-05 · Ortak adlar

`EventType` üyeleri kartlardaki gibi büyük harf ve alt çizgiyle (`FACE_MISSING`), `SessionState` üyeleri PascalCase (`ConsentPending`) yazıldı. Aynı adlar tarayıcı, görüntü servisi, ajan ve veritabanı arasında dolaştığı için her katmanda çeviri yapmak yerine tek yazımı koruyoruz. `EnumContractTests` bu listeleri kartlarla karşılaştırıyor.

- **E2/E3:** JSON'da `JsonStringEnumConverter` adlandırma politikası olmadan kullanılmalı, yoksa `"FACE_MISSING"` başka bir biçime dönüşür.
- **D1:** `contracts.md`'deki olay adları bu listeyle aynı olmalı.

---

## K-06 · Örnek veri ve şifreler

`DevDataSeeder` yalnızca Development ortamında, API açılırken çalışıyor. Veritabanında kullanıcı varsa hiçbir şey yapmıyor. Kartta istenen veriyi oluşturuyor: 1 yönetici, 1 değerlendirici, 2 aday, 3 soruluk 1 sınav.

Örnek veriyi göçe (`HasData`) koymadık, çünkü göçteki şifre özeti production veritabanına da giderdi. Şifre koda yazılmıyor; `Seed:DefaultPassword` ayarından okunuyor (en az 12 karakter). Ayar yoksa kullanıcılar şifresiz oluşuyor ve giriş yapılamıyor.

```powershell
cd api
dotnet user-secrets set "Seed:DefaultPassword" "<en-az-12-karakter>" --project src/AIGuard.Api
```

Örnek hesaplar: `admin@aiguard.local`, `reviewer@aiguard.local`, `aday1@aiguard.local`, `aday2@aiguard.local`.

Şifre özetleme tek bir arayüzden yapılıyor: `Application/Abstractions/IPasswordHasher`. Şu anki uygulaması `Infrastructure/Security/IdentityPasswordHasher` (ASP.NET Core Identity, PBKDF2). E2'de giriş ve şifre belirleme de bu arayüzü kullanırsa, ileride BCrypt veya Argon2'ye geçmek yalnızca bu sınıfı değiştirmek demek olur. `Verify` bozuk bir özetle karşılaşırsa istisna fırlatmıyor, `false` dönüyor.

---

## K-07 · Göçler

API açılırken göç uygulamıyor; şema değişiklikleri `dotnet ef database update` ile elle yapılıyor. Birden fazla API örneği aynı anda göç çalıştırmaya kalkabileceği ve hatalı bir göçün fark edilmeden veriyi değiştirebileceği için bu yolu seçtik. Docker Compose tarafında (E1b) ayrı bir migrate adımı daha uygun olur.

Göç eklemek için:

```powershell
cd api
dotnet tool restore
dotnet ef migrations add <KartKodu_KisaAd> --project src/AIGuard.Infrastructure --startup-project src/AIGuard.Api --output-dir Persistence/Migrations
dotnet ef database update --project src/AIGuard.Infrastructure --startup-project src/AIGuard.Api
```

- `dotnet tool restore` repodaki `dotnet-ef` sürümünü (8.0.11) kuruyor; bilgisayarınızda başka bir sürüm olsa da herkes aynısını kullanıyor.
- `migrations add` veritabanına bağlanmıyor (`DesignTimeDbContextFactory`), `database update` bağlanıyor.
- İki kişi aynı anda göç eklerse `AppDbContextModelSnapshot.cs` çakışır. Göç eklemeden önce `dev`'i çekin; çakışma olursa kendi göçünüzü `migrations remove` ile kaldırıp güncel `dev` üzerinde tekrar ekleyin.
- Modeli değiştirip göç eklemeyi unutursanız `Migrations_are_in_sync_with_model` testi CI'da hata verir.

---

## K-08 · Gizli değerler

| Değer | Saklama | Gerekçe |
|---|---|---|
| Şifre | `User.PasswordHash` | Tek yönlü, tuzlu ve yavaş özet |
| Davet belirteci, yenileme belirteci, eşleştirme kodu | SHA-256 özeti (`…Hash` alanları) | Rastgele ve uzun değerler; veritabanı ele geçse bile kullanılamaz. Arama özet üzerinden yapılır |
| Ajan oturum anahtarı | Veritabanında SHA-256 özeti (`AgentPairing.SessionKeyHash`); anahtarın kendisi API belleğinde (K-21) | Y2 kartı GAB'a göre veritabanında yalnızca özet istiyor; HMAC doğrulaması bellekteki anahtarla yapılıyor |
| Yüz vektörü | `ReferenceFaceTemplate.EncryptedVector`, AES-GCM | KVKK kapsamında özel nitelikli veri |
| Kanıt karesi | Dosya deposunda şifreli; tabloda yalnızca `StorageKey` | Büyük dosyaları veritabanı yedeklerinin dışında tutmak için |

`KeyVersion` alanları anahtar değiştirildiğinde eski kayıtların hangi anahtarla açılacağını belirtiyor. Anahtarlar ortam değişkenlerinden okunuyor.

GAB'da ajan için "oturum anahtarı özeti" yazıyor. A1'de özetten HMAC imzası doğrulanamadığı için anahtarı şifreli tutmayı planlamıştık; Y2 kartının revize hâli GAB'ı esas aldı: veritabanında yalnızca özet, anahtarın kendisi API belleğinde (K-21). `EncryptedSessionKey` alanı bu yüzden kullanılmıyor (S-16). Diğer şifreli alanlar için ortak sınıf A3'te yazıldı: `IFieldEncryptor` (K-26).

---

## K-09 · Testler

| Proje | Kapsam | Veritabanı |
|---|---|---|
| `AIGuard.UnitTests` | Katman kuralları, servis kayıtları, enum listeleri, model kuralları (indeksler, şablonda fotoğraf alanı olmaması, düz metin gizli değer olmaması, göç-model uyumu), denetim kaydı koruması, şifre özetleme | Gerekmiyor |
| `AIGuard.IntegrationTests` | Göçlerin boş veritabanına uygulanması, kısıtların gerçekten çalışması, eşzamanlı güncelleme, örnek veri | PostgreSQL 16 |

Docker herkeste olmadığı için Testcontainers kullanmıyoruz. Entegrasyon testleri `ConnectionStrings__Default` değişkenindeki sunucuya bağlanıyor, her test sınıfı için `aiguard_it_<guid>` adında geçici bir veritabanı açıp sonunda siliyor. Bunun için kullanıcının `CREATEDB` yetkisi olmalı. Değişken tanımlı değilse bu testler atlanıyor; CI'da postgres servisi olduğu için orada her zaman çalışıyorlar.

```powershell
cd api
$env:ConnectionStrings__Default = "Host=localhost;Port=5432;Database=postgres;Username=postgres;Password=<şifre>"
dotnet test
```

---

## K-10 · Denetim kaydı

`AuditLog` yalnızca eklemeli olacak şekilde iki adımda korunuyor:

1. **A1:** Özellikler `init`. `AppendOnlyAuditLogInterceptor` güncelleme veya silme içeren bir `SaveChanges` çağrısını reddediyor. `audit_logs`'a giden yabancı anahtarlar `Restrict`, çünkü `Cascade` ya da `SetNull` kaydı dolaylı yoldan değiştirebilirdi.
2. **A5:** Veritabanında `audit_logs` için tetikleyici: güncelleme ve `TRUNCATE` hiç, silme yalnızca 1 yıldan eski kayıtta kabul. `ExecuteUpdate`, `ExecuteDelete` ve ham SQL interceptor'a uğramadığı için bu ikinci adım gerekliydi. Yetki geri almak yerine tetikleyici seçildi, çünkü uygulama tabloların sahibiyle bağlanıyor (K-32, S-7).

`OldValue`/`NewValue` alanlarına şifre özeti, belirteç, anahtar veya yüz vektörü yazılmamalı.

---

## K-11 · Veritabanı kısıtları

Kuralların bir kısmını uygulama kodunun yanında veritabanında da tanımladık. Eşzamanlı iki istek uygulama kontrolünü birlikte geçse bile veritabanı ikincisini reddediyor.

| Kısıt | Sağladığı | Kart |
|---|---|---|
| `exam_sessions (exam_id, candidate_id)` benzersiz, iptal edilenler hariç (`WHERE state <> 'Cancelled'`) | Aday başına tek oturum. Rızayı reddeden adayın iptal edilen oturumu hakkı tüketmiyor (FR-10); hakkın kullanıldığı an `ExamAssignment.AttemptUsedAt`'te | E4 |
| `agent_signals (agent_pairing_id, nonce)` benzersiz | Sinyal tekrar gönderilemez | Y2 |
| `answers (exam_session_id, seq)` benzersiz | Aynı cevap iki kez kaydedilmez | E4, S3 |
| `users.normalized_email` benzersiz | Büyük/küçük harf farkıyla ikinci hesap açılamaz | E2 |
| `refresh_tokens.token_hash`, `users.invite_token_hash`, `agent_pairings.pairing_code_hash` benzersiz | Belirteçle arama tek kayıt döner | E2, Y1 |
| `reference_face_templates.user_id` benzersiz | Aday başına tek şablon | A3 |
| `reviewer_decisions.exam_session_id` benzersiz | Oturum başına en fazla bir karar | A4 |
| `evidence_frames.event_id` benzersiz | Olay başına en fazla bir kanıt | A5 |
| `risk_settings (exam_id, event_type)` benzersiz, NULLS NOT DISTINCT | Olay türü başına tek ayar | A2 |
| `ck_questions_*` | En az iki seçenek, doğru seçenek aralıkta | E3 |
| `ck_exams_*` | Süre > 0, pencere bitişi > başlangıç, saklama > 0 | E3 |
| `ck_consent_records_session_matches_type` | Oturum rızası bir oturuma bağlı, biyometrik rıza değil | A3 |
| `ck_reference_face_templates_vector_size` | Şablona 8 KB'tan büyük veri yazılamaz | A3 |
| `ck_events_false_alarm_marker` | Yanlış alarmı kimin ve ne zaman işaretlediği zorunlu | A4 |
| `exam_sessions.xmin` | Aynı oturumu eşzamanlı güncelleyen ikinci istek `DbUpdateConcurrencyException` alır | E4 |

Benzersizlik ihlali `PostgresException.SqlState == "23505"`, check ihlali `"23514"` olarak geliyor. Uçlarda bunları 409/400 gibi anlamlı yanıtlara çevirmek gerekiyor; veritabanının hata mesajı istemciye gönderilmemeli.

---

## K-12 · Silme davranışları

| İlişki | Davranış | Gerekçe |
|---|---|---|
| Sınav → soru, atama, risk ayarı | Cascade | Sınav olmadan anlamları yok |
| Sınav → oturum | Restrict | Oturumlar rapor ve itiraz için gerekli |
| Oturum → cevap, olay, doğrulama, ajan eşleştirme, karar | Cascade | Saklama süresi dolunca oturumla birlikte silinebilir |
| Olay → kanıt karesi | Cascade | Dosyanın kendisini A5'teki silme servisi siler |
| Kullanıcı → yenileme belirteci, yüz şablonu | Cascade | Gereksiz veri bırakmamak için |
| Kullanıcı → oturum, atama, rıza, karar, denetim | Restrict | Kullanıcılar silinmiyor, pasife alınıyor (`IsActive = false`) |
| Rıza kaydı → kullanıcı / oturum | Restrict | Rıza kaydı KVKK açısından ispat |
| Cevap → soru | Restrict | Cevaplanmış soru silinirse cevaplar anlamsızlaşır |

---

## K-13 · Diğer kartlar için eklenen alanlar

A1 kartında geçmeyen bazı alanları, ilgili kartlar başladığında yeni göç gerekmesin diye şimdiden ekledik. Kullanmadığınız bir alan olursa silmeden önce haber verin.

| Alan | Kart |
|---|---|
| `User.InviteTokenHash`, `InviteExpiresAt`, `InviteAcceptedAt`, `FailedLoginCount`, `LockoutEndAt`; `RefreshToken.ReplacedByTokenId` | E2 |
| `Exam.Type`, `RetentionDays` | E3 |
| `ExamSession.EndsAt`, `Version`; `Answer.Seq`, `ClientTime`, `Unmonitored` | E4 |
| `ExamSession.Flags`, `InitialIpAddress`, `RiskScore`; `Event.ScoreContribution`, `Reason`, `ReceivedAt` | A2 (`ReceivedAt` A6'daki gecikme ölçümü için de kullanılacak) |
| `ExamSession.VerificationAttempts`; `ConsentRecord.TextVersion` | A3 |
| `Event.IsFalseAlarm`, `FalseAlarmMarkedById`, `FalseAlarmMarkedAt` | A4 |
| `EvidenceFrame.StorageKey`, `KeyVersion`, `DeleteAfter` | A5 |
| `ExamSession.ContinueJustification` | Y4 (kullanılıyor, K-25) |
| `AgentPairing.EncryptedSessionKey`, `LastSignalAt`; `AgentSignal.SignatureValid` | Y2 |
| `AgentPairing.Platform` (Windows / macOS) | Y1, Y7a, Y7b (GAB nesne modeli) |
| `ExamAssignment.AttemptUsedAt` (oturum hakkı kullanıldı mı) | E4 (GAB nesne modeli, FR-10) |
| `SessionFlags.PermissionGap` (izinsiz geçen süre) | A2, S4 (GAB FR-17) |

GAB'daki "Müdahale" varlığını canlı gözetim kapsamdan çıktığı için eklemedik.

---

## K-14 · Katmanlar

| Proje | İçerik |
|---|---|
| `AIGuard.Api` | Controller'lar, SignalR hub'ları, `Program.cs`. İsteği alıp servisi çağırır, sonucu HTTP yanıtına çevirir. |
| `AIGuard.Application` | Servisler (iş kuralları), DTO'lar ve `Abstractions/` altındaki arayüzler |
| `AIGuard.Domain` | Varlıklar ve enum'lar; hiçbir pakete bağlı değil |
| `AIGuard.Infrastructure` | `AppDbContext`, göçler, PostgreSQL ayarları, şifreleme, dosya deposu, dış servis istemcileri |

Bağımlılıklar yalnızca `Api → Application → Domain` ve `Infrastructure → Application + Domain` yönünde. `ArchitectureTests` ters yöndeki bir referansı yakalıyor.

Örnek olarak E3'teki sınav oluşturma şöyle yerleşir:

1. `Application/Exams/ExamService.cs`: kurallar ve `IAppDbContext` ile kayıt. İstek ve yanıt DTO'ları aynı klasörde.
2. `Application/DependencyInjection.cs`: `services.AddScoped<ExamService>();`
3. `Api/Controllers/ExamsController.cs`: `ExamService`'i çağırır, yetki özniteliği burada.
4. Dış bir sisteme bağlanmak gerekiyorsa (görüntü servisi, e-posta vb.) arayüz `Application/Abstractions/` altına, uygulaması `Infrastructure/` altına yazılır.

**Neden `IAppDbContext`:** Servislerin Npgsql'e veya göç ayrıntılarına bağlanmadan sorgu yazabilmesi için. `DbSet` zaten repository, `SaveChangesAsync` da unit of work işlevi gördüğünden ayrıca repository sınıfı yazmadık. Bunun karşılığında Application, EF Core'un sağlayıcıdan bağımsız paketine bağlı. Yeni bir varlık eklerken `DbSet`'i hem `AppDbContext`'e hem `IAppDbContext`'e eklemek gerekiyor; unutulursa test hata verir.

**Varlıklar:** Varlıkların özellikleri dışarıdan değiştirilebilir, kurallar servislerde duruyor. Proje süresi ve ekip büyüklüğü düşünülünce bunu yeterli bulduk. Tek istisna önerimiz oturum durumları: E4'teki geçiş kurallarının Domain'de tek bir sınıfta toplanması (ör. `Domain/Sessions/SessionStateMachine.cs`) ve `State` alanının yalnızca oradan değiştirilmesi. Böylece her geçiş veritabanı olmadan test edilebilir.

**Hatalar:** Kısıt ihlalleri ve beklenen iş hataları servis katmanında anlamlı hatalara çevrilmeli. Ortak hata biçimi (ProblemDetails) E2/E3 ile birlikte kurulacak.

---

## K-15 · Zaman

İş kuralına giren zamanlar (sınav bitişi, belirteç ve davet süreleri, kilit bitişi, saklama süresi, ajan sinyal zaman aşımı) `TimeProvider` üzerinden alınıyor. `AddApplication` içinde `TimeProvider.System` kayıtlı; servisler bunu constructor'dan alıp `GetUtcNow()` kullanıyor.

Bu sayede "süre dolunca otomatik teslim" (E4) veya "saklama süresi dolan veriler silinir" (A5) gibi testler `FakeTimeProvider` ile saati ileri alarak, beklemeden yazılabiliyor (`Microsoft.Extensions.TimeProvider.Testing` paketi).

`CreatedAt`, `ReceivedAt` gibi yalnızca kaydın oluştuğu anı tutan alanlarda `DateTimeOffset.UtcNow` varsayılanı kalabilir; bu alanlara göre bir karar verilmiyor.

---

## K-16 · Olayları kim üretiyor

Kartta olay ucunun gövdesinde `type` ve `source` alması yazıyor. Bunu olduğu gibi uygularsak adayın tarayıcısı kendi adına kamera veya ajan olayı gönderebilir, kaynağı taklit edebilir ya da olayları hiç göndermeyebilir. İstemciden gelen bilgiye güvenmeme ilkesi gereği şöyle ayırdık:

| Olaylar | Üreten | Yol |
|---|---|---|
| `TAB_BLUR`, `FULLSCREEN_EXIT`, `COPY_PASTE`, `RIGHT_CLICK`, `PERMISSION_REVOKED` | Tarayıcı | `POST /api/sessions/{id}/events` → `EventService.RecordBrowserEventAsync` |
| Kamera ve ses olayları | API, görüntü servisinin sonucuna göre (D4, D5) | `EventService.RecordSystemEventAsync` |
| Ajan olayları | API, imzalı sinyal doğrulandıktan sonra (Y2–Y4) | `EventService.RecordSystemEventAsync` |
| `IP_CHANGE` | API (`SessionIpGuard`) | `EventService.RecordSystemEventAsync` |
| `CONNECTION_LOST`, `MONITORING_GAP` | API (E4, vision istemcisi) | `EventService.RecordSystemEventAsync` |

- Kaynak her zaman `Domain/Events/EventCatalog` üzerinden belirleniyor; istekteki `source` alanı yok sayılıyor.
- Tarayıcı olayının başlangıç zamanı da istemciden alınmıyor: `alınma anı − süre`.
- Tarayıcı olaylarında sunucu tarafında hız sınırı var: aynı oturum ve aynı türden saniyede en fazla bir olay. S4'teki tarayıcı sınırlamasına güvenilmiyor.
- Tarayıcı olaylarında serbest metin/JSON alanı yok. Değerlendirici ekranında gösterilecek veriyi aday belirleyemesin (XSS) ve pano içeriği gibi kişisel veri yanlışlıkla kaydedilmesin. İstekte gönderilen fazladan alanlar yok sayılıyor.
- Uçta gövde en fazla 2 KB (`[RequestSizeLimit]`). Bu sınır Kestrel'de uygulanıyor, TestServer'da uygulanmıyor; bu yüzden elle doğrulandı.
- Sunucu içi olaylarda başlangıç zamanı geçmişte olabilir (ör. kare analizi), 5 saniyeden fazla ileride olamaz. Birkaç saniye ileri tarihli olay "şimdi" sayılıyor ki skora hemen girsin.
- Sunucu içi olaylardaki ek bilgi (`payload`) en fazla 4 KB ve geçerli bir JSON nesnesi/dizisi olmalı. Bu veri yalnızca sunucu kodundan geliyor.
- Uç, skoru veya katkıyı yanıtta döndürmüyor; aday hangi davranışın ne kadar puan getirdiğini görmemeli.

**Sınırlılık:** Tarayıcının bildirdiği süreye (`durationSec`) güvenilemez; aday sekme değiştirme süresini 0 gösterebilir. Tarayıcıyı aday kontrol ettiği için olayı hiç göndermemesi de mümkün. Bu, istemci tarafı izlemenin bilinen sınırı (GAB 1.2). Ağırlıklar bu yüzden kısa olayları da anlamlı puanlıyor.

**Yetki (E2'de yapıldı):** Uç yalnızca `Candidate` rolüne açık ve aday yalnızca kendi oturumuna olay yazabiliyor (K-20). `[DevelopmentOnly]` kaldırıldı.

**IP kontrolü (FR-22):** `SessionIpGuard.CheckAsync` oturumla ilgili her istekte çağrılmalı (E4'ün uçları dahil). İlk IP oturuma yazılıyor; farklı bir IP gelince bir kez `IP_CHANGE` üretiliyor. `::ffff:1.2.3.4` ile `1.2.3.4` aynı sayılıyor. API proxy arkasındaysa `X-Forwarded-For` yalnızca bilinen proxy'den kabul edilmeli (E1b). **E1b'de yapıldı:** Compose'da `web` (nginx) API'nin önünde. `Api/TrustedProxySetup` başlığı yalnızca `ForwardedHeaders:KnownNetworks` ayarındaki adresten (web container'ı, 172.30.47.10) kabul ediyor. Ayar yoksa (Docker'sız çalışma) hiçbir şey değişmiyor.

---

## K-17 · Risk skoru

Skor `Application/Risk/RiskEngine` içinde, veritabanına dokunmayan bir fonksiyonla hesaplanıyor. Aynı olaylar ve aynı an için her zaman aynı sonuç çıkıyor; rapor ve inceleme ekranları (A4) skoru istedikleri an için yeniden hesaplayabiliyor.

```
katkı = ağırlık × süreÇarpanı × tekrarÇarpanı × e^(−azalma × geçen dakika)
skor  = Σ katkı
```

| Bileşen | Tanım | Gerekçe |
|---|---|---|
| süreÇarpanı | Anlık olayda 1, süreli olayda `1 + ln(1 + süre / 10 sn)` | Uzun olay daha ağır, ama 10 dakikalık bakış 60 kat ağır olmuyor |
| tekrarÇarpanı | Aynı türün n. tekrarında `min(1 + 0,25 × (n − 1), 2)` | Tekrarlayan davranış daha şüpheli, ama sınırsız büyümüyor |
| geçen dakika | Olayın **bitişinden** değerlendirme anına | Süren bir olay bitmeden azalmaya başlamıyor |
| `MaxTotal` | Türün toplam katkısının üst sınırı | `HYPERVISOR_INFO` gibi bilgi olayları ajan her sinyalde bildirse bile oturumu riskli yapamıyor |
| Tür eşiği (`Threshold`) | Türün toplam katkısı bu değere ulaşırsa oturum riskli | Sanal makine, yasaklı uygulama, kimlik uyuşmazlığı ve geçersiz ajan imzası tek başına incelemeyi gerektiriyor |
| Oturum eşiği | Skor ≥ `SessionThreshold` (varsayılan 10) ise riskli | Küçük olayların birikmesi |

- **`Risky` kalıcı:** Bir kez konunca skor zamanla düşse de kalkmıyor; değerlendirici neden riskli olduğunu görebilmeli.
- **Yanlış alarm:** Yanlış alarm işaretli olaylar (A4) skora girmiyor.
- **Sınav bitince:** Skor bitiş anında sabitleniyor; rapor ekranında sonradan azalmıyor.
- **`MONITORING_GAP`:** Ağırlığı 0. Bu adayın değil sistemin sorunu; yalnızca `MonitoringGap` işaretini koyuyor.
- **`PERMISSION_REVOKED`:** Puan eklemenin yanında `PermissionGap` işaretini koyuyor. GAB'a göre izinsiz geçen süresi olan oturum, risk skorundan bağımsız olarak incelemeye düşüyor (FR-17).
- **Kayıtlı katkı:** `Event.ScoreContribution`, olayın kaydedildiği andaki katkısı. Skorla aynı hesaptan alınıyor (tekrar ve tür üst sınırı dahil); üst sınıra takılmış bir olayda 0 görünüyor. Zamanla azalmış değeri görmek için hesaplayıcı istenen an için yeniden çalıştırılmalı.
- **Eşik kararı:** Yuvarlanmamış skorla veriliyor; 9,99996 gibi bir değer "riskli" sayılmıyor. Saklanan skor 4 basamağa yuvarlanıyor.
- **Gerekçe metni:** Sınavın başladığı ana göre yazılıyor ("12. dakikada 8 sn telefon görüldü"); sınav başlamadan önceki olaylarda "Sınav başlamadan önce …".

**Ayarlar:** Ağırlıklar `api/src/AIGuard.Api/riskconfig.json` dosyasında. Her olay türü için ayar zorunlu; eksik veya hatalı değer varsa uygulama açılmıyor (`RiskOptionsValidator`). Şu anki değerler başlangıç tahmini; pilot oturumda ayarlanıp deneyler boyunca sabit tutulacak (Talimat, 9. hafta). Testler kendi sabit ayarlarını kullandığı için ağırlıkları değiştirmek testleri bozmuyor; yalnızca `RiskConfigTests` yayındaki dosyanın tutarlılığını kontrol ediyor.

---

## K-18 · Aynı oturuma eşzamanlı olay yazımı

Bir oturuma aynı saniyede kamera, ses ve tarayıcı olayı gelebiliyor. Her olay oturumun `RiskScore` ve `Flags` alanlarını güncellediği için `xmin` iyimser kilidi çakışma hatası veriyordu. Yeniden deneme yükü yalnızca azaltıyordu, çözmüyordu.

Bu yüzden `EventService` her olayı bir işlem içinde yazıyor ve önce `IAppDbContext.LockExamSessionAsync` ile oturum satırını kilitliyor (`SELECT … FOR UPDATE`). Aynı oturuma gelen yazmalar sıraya giriyor; farklı oturumlar birbirini beklemiyor. Bu sayede:

- Skor her zaman o ana kadarki tüm olaylarla hesaplanıyor.
- Hız sınırı kontrolü eşzamanlı isteklerde atlatılamıyor.

`LockExamSessionAsync` PostgreSQL'e özgü SQL içerdiği için Infrastructure'da, `IAppDbContext` arkasında duruyor.

**E4'e not:** Oturum durumunu değiştiren işlemler (teslim, otomatik teslim, bağlantı kesildi) de aynı kilidi kullanırsa olay yazımıyla çakışmaz. Kullanmazsa `DbUpdateConcurrencyException` alabilir ve yeniden denemesi gerekir.

---

## K-19 · Tarayıcı ile ajanın eşleştirilmesi

FR-11: sınavı açan tarayıcı ile güvenlik ajanının aynı bilgisayarda çalıştığı doğrulanmalı. Akış:

1. Oturum `AgentPairing` durumundayken tarayıcı `POST /api/sessions/{id}/agent-code` ile kod alıyor (UC-08 adım 1). Kod adaya gösterilmiyor.
2. Tarayıcı kodu `POST http://127.0.0.1:47321/pair { code }` ile ajana gönderiyor.
3. Ajan kodu `POST /api/agent/pair { code, os }` ile TLS üzerinden sunucuya iletiyor. Sunucu kodu doğrulayıp kullanılmış sayıyor, işletim sistemini (`AgentPairing.Platform`) ve eşleşme zamanını kaydediyor.

`/api/agent/pair` JWT ile değil eşleştirme koduyla korunuyor; ajanın JWT'si yok. Y2'deki sinyal uçları da HMAC ile korunacak (S-14).

**"Aynı bilgisayar" kanıtı neye dayanıyor:** Ajan yalnızca `127.0.0.1`'i dinliyor; ağdaki başka bir bilgisayar bu porta bağlanamıyor. Kod tarayıcıdan yalnızca bu yolla çıktığı için kodu sunucuya getirebilen ajan, tarayıcıyla aynı bilgisayardadır. Başka bilgisayardaki bir ajanın tek şansı kodu tahmin etmek. Kod 256 bit rastgele olduğu için bu pratikte imkânsız, bu yüzden deneme sayısı sınırı koymadık.

| Kural | Gerekçe |
|---|---|
| Kod 5 dakika geçerli, tek kullanımlık (kartta önerilen süre) | Tarayıcı kodu hemen gönderiyor; sızan bir kodun işe yarayacağı süre kısa kalıyor |
| Kod yalnızca oturum `AgentPairing` durumundayken üretiliyor | Sınav başladıktan sonra yeni kod alınıp oturuma başka bir ajan bağlanamasın |
| İşletim sistemi (`os`) zorunlu; bildirilmezse eşleşme reddediliyor, kod tüketilmiyor | Ajan değerlendirmesi (Y7a, Y7b) sonuçları işletim sistemine göre ayırıyor. Değeri tarayıcı değil ajanın platform modülü veriyor |
| Veritabanında yalnızca kodun SHA-256 özeti | K-08 ile aynı: veritabanı okunsa bile geçerli kod elde edilemiyor |
| Yeni kod istenince eskisi geçersiz; oturum başına tek `AgentPairing` kaydı | Ajan yeniden başlarsa tarayıcı yeni kodla tekrar eşleştirebilsin |
| Tek kullanım, oturum satırı kilitlenerek sağlanıyor (K-18) | Aynı kodla eşzamanlı iki istekten yalnızca biri eşleşiyor. `ExecuteUpdate` Application'ı ilişkisel EF paketine bağlayacağı için kullanılmadı |
| Red nedeni (yok / süresi dolmuş / kullanılmış / oturum kapalı) yanıtta ayrılmıyor | Kodun var olup olmadığı dışarıya sızmasın |
| Ajan sunucu adresini `https` değilse kabul etmiyor (`http` yalnızca localhost) | Kod ağda açık metin giderse yolda okunup kullanılabilir |

**Ajanın yerel ucu:** CORS başlıkları yalnızca tarayıcının yanıtı okumasını engelliyor, isteğin çalışmasını engellemiyor. Bu yüzden ajan izinsiz origin'den gelen isteği 403 ile reddediyor ve kodu sunucuya hiç göndermiyor. Diğer kurallar:

- Origin başlığı olmayan istek reddediliyor; eşleştirme yalnızca tarayıcıdan.
- `Host` başlığı `127.0.0.1` veya `localhost` değilse istek reddediliyor. Kötü niyetli bir site kendi alan adını 127.0.0.1'e çözdürse bile (DNS rebinding) geçemiyor.
- Yalnızca JSON gövde kabul ediliyor. Böylece tarayıcı her istekten önce ön kontrol (preflight) yapıyor.
- Ön kontrol yanıtında `Access-Control-Allow-Private-Network: true` başlığı var (Chrome'un yerel ağ erişimi kuralı). Tarayıcı denemeleri: `docs/tarayici-deneme-notlari.md`.

**Ajan projesi:** Ortak kod `AIGuard.Agent.Core`'da. `AIGuard.Agent.Windows` ve `AIGuard.Agent.MacOS` yalnızca giriş noktası ve kendi `IDeviceInspector` uygulamasını içeriyor. Windows cihaz incelemesi Y3'te yapıldı (K-22).

**Yetki (E2'de yapıldı):** Kod üreten uç yalnızca `Candidate` rolüne ve oturumun sahibine açık; `/api/agent/pair` `[AllowAnonymous]`, kanıt kodun kendisi (K-20).

---

## K-20 · Kimlik doğrulama ve yetkilendirme (E2)

FR-01–FR-03. Önyüzle sözleşme `web/src/api/auth.ts` ve `client.ts` ile birebir aynı; bir alanı değiştirirseniz ikisini birlikte değiştirin.

| Uç | Yetki | Gövde → Yanıt |
|---|---|---|
| `POST /api/auth/login` | açık | `{email, password}` → `200 {accessToken, accessTokenExpiresAt, refreshToken}` · 401 · 429 (kilit) |
| `POST /api/auth/refresh` | açık | `{refreshToken}` → `200` yeni çift · 401 |
| `POST /api/auth/logout` | açık | `{refreshToken}` → `204` (belirteç yoksa da 204) |
| `POST /api/auth/set-password` | açık | `{token, password}` → `204` · 400 |
| `POST /api/auth/forgot-password` | açık | `{email}` → her durumda `202` (K-33) |
| `POST /api/auth/reset-password` | açık | `{token, password}` → `204` · 400 (K-33) |
| `POST /api/auth/change-password` | giriş yapmış | `{currentPassword, newPassword}` → `204` · 400 |
| `POST /api/users` | Admin | `{fullName, email, role}` → `201 {id}` · 400 · 409; davet e-postası gider |
| `GET /api/users?role=` | Admin | → `[{id, fullName, email, role, isActive, inviteStatus, createdAt}]` |
| `PATCH /api/users/{id}` | Admin | `{role?, isActive?}` → `204` · 400 · 404 |

- `change-password` kartta yok; GAB 3.4.5'teki "Profil → Şifre Değiştir" ve S1'deki ekran için eklendi (adı Şeyma'nın önyüzünden).
- `GET` ve `PATCH /api/users` kartta yok; FR-03 (Zorunlu) ve E6'daki yönetici ekranı için eklendi. Yönetici kendi rolünü veya durumunu değiştiremiyor (sistemde yönetici kalmayabilir).
- Açık kayıt ucu yok.

**Belirteçler**

| Kural | Değer | Gerekçe |
|---|---|---|
| Erişim belirteci | HMAC-SHA256 JWT, 15 dk; talepler `sub`, `role`, `email`, `name`, `jti` | Önyüz kısa adları okuyor (`web/src/auth/jwt.ts`); `MapInboundClaims = false` |
| Anahtar | `JWT_SECRET` (ortam değişkeni / user-secrets), en az 32 bayt; yoksa uygulama açılmıyor | Koda gömülü varsayılan yok |
| Yenileme belirteci | 256 bit rastgele, 7 gün, tek kullanımlık; veritabanında SHA-256 özeti (K-08) | Her kullanımda yenisi veriliyor (rotation); kartta süre yok |
| Yenilenmiş belirteç tekrar gelirse | Kullanıcının bütün yenileme belirteçleri iptal | Çalınma belirtisi; saldırgan mı kullanıcı mı bilinemiyor |
| Eşzamanlı yenileme | `refresh_tokens.xmin` iyimser kilidi; ikinci istek 401 | Tek kullanım iki eşzamanlı istekle aşılmasın |
| Davet | 72 saat, tek kullanımlık; kullanılınca özet siliniyor | Kart |
| Hatalı giriş | 5 denemede 15 dk kilit (429); kilitliyken şifre denenmiyor | Kart; 15 dk bizim seçimimiz |
| Şifre kuralı | 8–128 karakter, yalnızca boşluk olamaz | NIST SP 800-63B; üst sınır PBKDF2'yi yormamak için |
| Şifre değişince | Bütün yenileme belirteçleri iptal | Çalınmış oturum kapanmalı; mevcut sekme de en geç 15 dk sonra yeniden giriş ister |

**Her istekte kullanıcı kontrolü (FR-02).** JWT'nin imzası ve süresi geçerli olsa da `OnTokenValidated` kullanıcıyı veritabanından okuyor: pasif ya da rolü belirteçtekinden farklıysa istek 401 alıyor. Pasife alınan kullanıcının yenileme belirteçleri de iptal ediliyor.

**Varsayılan olarak giriş gerekli.** `FallbackPolicy = RequireAuthenticatedUser`. Yeni bir uç yazarken rolü belirtin (`[Authorize(Roles = nameof(UserRole.Admin))]`). Herkese açık uçlar yalnızca şunlar: `/health`, `api/auth/*` (change-password hariç), `/api/agent/pair` (kanıt eşleştirme kodu). Yeni bir açık uç gerekirse `[AllowAnonymous]` ve gerekçesi yazılmalı. Y2'deki ajan sinyal ucu da JWT değil HMAC ile korunacağı için `[AllowAnonymous]` olacak.

**Oturum sahipliği.** Oturum kimliği alan aday uçları önce `SessionAccessService.IsCandidateOfAsync(sessionId, User.GetUserId())` çağırıyor; başkasının oturumuna 403 değil 404 dönüyor (oturumun var olduğu bilgisi sızmasın). E4, A3 ve S4'teki yeni oturum uçları da aynı kontrolü yapmalı. Değerlendiricinin "yalnızca atandığı sınav" kontrolü E3/A4'te benzer bir yöntemle eklenmeli.

**Hata yanıtları.** ProblemDetails; kullanıcıya gösterilecek Türkçe metin `detail` alanında (önyüz bunu gösteriyor). Giriş hatasında e-postanın var olup olmadığı veya hesabın pasif olup olmadığı ayrılmıyor; var olmayan e-postada da sahte bir özet doğrulanıyor ki yanıt süresinden anlaşılmasın. `change-password`'da yanlış mevcut şifre 401 değil 400: 401 önyüzde belirteç yenilemeyi tetikleyip kullanıcıyı çıkarırdı.

**Denetim kaydı (FR-35).** `user.login`, `user.lockout`, `user.create`, `user.invite_accept`, `user.password_change`, `user.password_reset_request`, `user.password_reset` (K-33), `user.role_change`, `user.activate`, `user.deactivate`, `auth.refresh_reuse`. Eski ve yeni değere yalnızca rol ve durum yazılıyor (K-10).

**E-posta.** Kartta istendiği gibi sahte gönderici (`Infrastructure/Email/LoggingEmailSender`) davet bağlantısını loga yazıyor. Bağlantı `Web:BaseUrl` ayarı (varsayılan `http://localhost:5173`) + `/set-password?token=`. Bağlantı bir kimlik bilgisi olduğu için gerçek kullanımda SMTP gibi bir gönderici gerekir (S-15).

**Testlerde.** HTTP testleri `IntegrationTests/TestApi` ile yazılıyor: `Api.As(user)` kayıtlı kullanıcı adına belirteçli istemci, `Api.Anonymous()` girişsiz istemci, `Api.Emails.InviteTokenFor(email)` yakalanan davet belirteci. Testlerdeki JWT anahtarı sabit (`TestApi.JwtSecret`).

**Yerel kurulum.** `dotnet user-secrets set "JWT_SECRET" "<en-az-32-karakter-rastgele>" --project src/AIGuard.Api` (README).

---

## K-21 · Ajan sinyalleri ve oturum anahtarı (Y2)

FR-21: ajan sinyalleri sahte üretilememeli ve tekrar oynatılamamalı. Akış (UC-08 adım 3–5):

1. Eşleşmede (`POST /api/agent/pair`) sunucu 32 baytlık rastgele oturum anahtarı üretiyor ve yanıtta (`sessionKey`, Base64) TLS üzerinden ajana veriyor. Yeniden eşleşmede yeni anahtar üretiliyor, eskisi geçersiz.
2. Ajan anahtarı yalnızca bellekte tutuyor ve `Agent:SignalIntervalSeconds` (varsayılan 5 sn) aralıkla imzalı sinyal gönderiyor: `POST /api/agent/signal { sessionId, ts, nonce, indicators[], sig }`.
3. `sig = Base64(HMAC-SHA256(anahtar, "{sessionId}|{ts}|{nonce}|{indicatorsJson}"))`. `sessionId` küçük harf tireli Guid, `ts` Unix saniye, `indicatorsJson` gösterge nesnelerinin System.Text.Json varsayılanıyla sıkışık dizisi (`[]`, `[{"type":"VM_DETECTED","name":"VirtualBox","detail":"wmi"}]`; Y3, K-22). Biçim iki projede ayrı yazıldığı için (`Application/Agents/AgentSignature`, `Agent.Core/Signals/SignalSigner`) iki taraftaki `Known_answer` testi aynı sabit örnekte aynı imzayı bekliyor.

| Kural | Gerekçe |
|---|---|
| Veritabanında yalnızca anahtarın SHA-256 özeti (`SessionKeyHash`); anahtar `IAgentKeyStore` ile API belleğinde | GAB nesne modeli; HMAC doğrulamak için anahtarın kendisi gerekiyor. Bellekteki anahtar özetle eşleşmezse (eski anahtar, başka oturum) kullanılmıyor |
| İmza `CryptographicOperations.FixedTimeEquals` ile karşılaştırılıyor | Erken dönen karşılaştırma yanıt süresinden imzanın doğru baytlarını sızdırır |
| Kontrol sırası: imza → nonce tekrarı → zaman (±30 sn) | İmzası bozuk istekteki zaman ve nonce'a güvenilemez |
| Nonce tekrarı veritabanından kontrol ediliyor | Her sinyal zaten `AgentSignal` olarak saklanıyor ve `(eşleşme, nonce)` benzersiz (A1); kart "son N nonce" diyor, veritabanı bütün nonce'ları kapsıyor ve API yeniden başlasa da kayboluyor |
| Reddedilen sinyal `AGENT_SIGNAL_INVALID` olayı; ayrıntıda `{"reason":"signature"|"replay"|"stale"}` | Kart. Ajana yanıtta neden ayrılmıyor (401) |
| Her sinyal `AgentSignal` olarak saklanıyor, geçersizler dahil; `SignatureValid` yalnızca kabul edilenlerde true | Gecikmiş sinyalin imzası doğru olsa da kabul edilmiyor. Tekrar gönderilen sinyal ikinci kez saklanamıyor (benzersiz indeks), yalnızca olay yazılıyor |
| Anahtar bellekte yoksa (API yeniden başladı) sinyal 401, olay yazılmıyor | Ajan suçsuz; sinyaller doğrulanamadığı için 30 sn sonra `AGENT_SIGNAL_LOST` yine üretiliyor |
| Geçerli sinyal `LastSignalAt`'i sunucu saatiyle güncelliyor | 30 sn kuralı ajanın saatine bağlı olmasın |
| İlk geçerli ve göstergesiz sinyalde `AgentPairing → IdentityVerification` (Y3: yalnızca `HYPERVISOR_INFO` varsa da) | UC-08 adım 5. Durum makinesi (E4) gelince bu geçiş oraya taşınmalı. Gösterge varsa geçiş yok; gerekçeyle devam Y4'te |
| Oturum bitince (`Completed`, `Cancelled`, `Decided`) anahtar bellekten siliniyor, özet boşaltılıyor; sinyal 410 alıyor ve ajan anahtarı unutup göndermeyi bırakıyor | FR-21 |
| 30 sn sinyal yoksa (eşleşmeden ya da son geçerli sinyalden beri) `AGENT_SIGNAL_LOST`; her kesinti için tek olay, başlangıcı son sinyalin anı | Kart. Her denetimde yeni olay yazılsaydı skor kesinti süresince durmadan artardı |
| `/api/agent/signal` `[AllowAnonymous]`; kanıt HMAC imzası, gövde en fazla 8 KB (Y3'te 4 KB'tan çıktı), en fazla 32 gösterge | Ajanın JWT'si yok (K-20) |
| Anahtar, imza ve kod loglara yazılmıyor | Kart |

**Zamanlayıcı:** `Api/Agents/AgentSignalWatchdog` her 5 sn'de `AgentSignalMonitor.RunOnceAsync`'i çalıştırıyor: biten oturumların anahtarlarını siliyor, sessiz oturumlara `AGENT_SIGNAL_LOST` yazıyor. Mantık `Application`'da; testler saati ileri alarak bekleme yapmadan sınıyor.

**E4'e not:** Oturumu bitiren kod `AgentSignalService.RevokeAsync(sessionId)` çağırırsa anahtar hemen geçersiz oluyor; çağrılmazsa zamanlayıcı en geç 5 sn içinde yapıyor. `AgentPairing → IdentityVerification` geçişi durum makinesi gelince oraya taşınmalı.

**Sınırlılıklar:** API yeniden başlarsa bellekteki anahtarlar kaybolur, o oturumlar `AGENT_SIGNAL_LOST` alır (kart). Anahtarlar tek süreçte tutulduğu için API birden fazla örnekle çalıştırılırsa anahtar paylaşılmaz (S-17).

---

## K-22 · Cihaz göstergeleri (Y3)

FR-18, FR-19, UC-08 4a/4b. Ajan sanal makine, genel hipervizör ve yasaklı yazılım göstergelerini imzalı sinyalin `indicators` alanında gönderiyor; olayları API üretiyor (K-16).

**Biçim.** `indicators: [{ "type": "...", "name": "...", "detail": "..." }]`. `type` yalnızca `VM_DETECTED`, `HYPERVISOR_INFO` veya `FORBIDDEN_APP` olabilir; `name` en fazla 64, `detail` en fazla 128 karakter. Başka bir tür ya da eksik ad gelirse sinyal bozuk sayılıyor (400). İmzalanan metindeki `indicatorsJson` bu nesnelerin JSON'u (K-21 madde 3). Sunucuda `Application/Agents/AgentIndicator`, ajanda `Agent.Core/Platform/DeviceIndicator`; alan adları `JsonPropertyName` ile sabit.

| Kural | Gerekçe |
|---|---|
| Ajan yalnızca eşleşen göstergeleri gönderiyor; süreç adları ajanın dışına çıkmıyor, loga da yazılmıyor | KVKK, FR-19 |
| Gösterge yalnızca ilk görüldüğünde ve kaybolup yeniden göründüğünde olay oluyor; karşılaştırma önceki geçerli sinyalle, tür + ad üzerinden | S-11. Ajan 5 sn'de bir sinyal gönderdiği için her sinyalde olay yazılsaydı skor durmadan artardı. Uygulama kapatılıp yeniden açılırsa yeni olay |
| Olay ayrıntısı `{"name": "...", "detail": "..."}` | Değerlendirici neyin, nereden bulunduğunu görsün |
| `HYPERVISOR_INFO` tek başına oturumu bekletmiyor: başka gösterge yoksa `AgentPairing → IdentityVerification` | UC-08 4b. `riskconfig.json`'da ağırlık 0,5 ve `MaxTotal: 1`; oturumu riskli yapamıyor |
| VirtualBox ve VMware için yalnızca **konuk** izleri: WMI (`Win32_ComputerSystem`), BIOS (`Win32_BIOS`), konuk eklentisi kayıt anahtarı, konuk sürücüleri/servisleri | Bilgisayarda VirtualBox ya da VMware Workstation **kurulu olması** sanal makinenin içinde olunduğunu göstermez; ana bilgisayar kurulumunun anahtarları (`SOFTWARE\Oracle\VirtualBox`, `VBoxSup`, `vmx86` vb.) aranmıyor |
| Sanal makine bulunduysa `HYPERVISOR_INFO` ayrıca gönderilmiyor | Sanal makinenin içinde hipervizör zaten var; aynı şeyin iki kez bildirilmesi olur |
| Genel hipervizör `Win32_ComputerSystem.HypervisorPresent` ile; ayrıntıda bulunan bileşenler (`vmcompute` → Hyper-V, `WslService`/`LxssManager` → WSL, `com.docker.service` → Docker Desktop), hiçbiri yoksa "VBS ya da başka bir Windows bileşeni" | Kart: Hyper-V, WSL2, VBS, Docker |
| Uzak Masaüstü iki ayrı gösterge: `mstsc.exe` listede ("Uzak Masaüstü bağlantısı", aday başka bilgisayara bağlanıyor); dışarıdan bağlanılması `GetSystemMetrics(SM_REMOTESESSION)` ile ("Uzak Masaüstü oturumu") | Kart: mstsc adayın bilgisayarına bağlanılmasını göstermez. Ortak olay listesinde ayrı tür olmadığı için ikisi de `FORBIDDEN_APP` |
| Yasaklı yazılım listesi `forbidden-apps.json`, ajanın yanında (`Agent:ForbiddenAppsPath`); dosya yoksa ya da bozuksa ajan açılmıyor | Kart: liste yapılandırma dosyasında. Liste okunamadığında tespitin sessizce kapanması yerine ajanın açılmaması |
| `forbidden-apps.json` API container'ına bağlanmıyor | API bu dosyayı kullanmıyor; E1b'de bırakılan "compose'a eklenecek" notu kaldırıldı |
| Denetim sıklığı: sanal makine ve hipervizör bir kez, süreç listesi `Agent:ProcessScanIntervalSeconds` aralıkla (varsayılan 15 sn), uzak masaüstü oturumu her sinyalde | GAB 3.3.3: ortalama işlemci kullanımı %5'in altında. Ölçüm: tek çekirdeğe göre %1,1 (`docs/y3-windows-deneme-notlari.md`) |
| Bütün denetimler kullanıcı modunda | Kart: yönetici izni istenmiyor |
| Gövde sınırı 4 KB'tan 8 KB'a çıktı | Gösterge artık nesne; 32 gösterge 4 KB'a sığmıyor |

**Y4'e not:** Göstergeli oturumda (`VM_DETECTED` veya `FORBIDDEN_APP`) oturum `AgentPairing`'de bekliyor. Gerekçeyle devam ve `SessionFlags.Indicated` Y4'te.

**Sınırlılıklar:** OBS sanal kamerası OBS sürecinden anlaşılıyor; kamera aygıtı ayrıca denetlenmiyor. AnyDesk ve TeamViewer kurulunca arka planda servis çalıştırıyor (`AnyDesk.exe`, `TeamViewer_Service.exe`); servis açıkken aday uygulamayı açmasa da gösterge oluşuyor ve adaya servisi "Hizmetler"den durdurması söyleniyor (Y7a, S-32). Hyper-V konuğu (Hyper-V'de açılmış sanal makine) karta göre `HYPERVISOR_INFO` sayılıyor, `VM_DETECTED` değil. Sanal makine denemesi (VirtualBox konuğu, gerçek uygulamalar, RDP, VPN, SmartScreen): `docs/y7a-windows-degerlendirme.md`.

**macOS (Y5).** Çekirdek değişmeden çalışıyor; macOS modülü yalnızca `IDeviceInspector`'ı uyguluyor. `Platform` `"MacOS"`, gösterge biçimi ve "kurulum izi değil konuk izi" kuralı aynı. Parallels ve VMware için bakılan yerler: `kern.hv_vmm_present`, `system_profiler` model adı/kimliği, `IOPlatformExpertDevice` içindeki manufacturer/product/model. Adlar `Parallels` ve `VMware`. Ürün belli değilse (ör. UTM, `VirtualMac`) yalnızca `HYPERVISOR_INFO`. Bütün `ioreg` ağacı okunmuyor; ana bilgisayarda Parallels veya Fusion kurulu olması gösterge üretmiyor. Sonuç bir kez saklanıyor. Yasaklı yazılım ve VPN S6'da. Deneme: `docs/y5-macos-deneme-notlari.md`.

---

## K-23 · Sınav, soru ve atama yönetimi (E3)

FR-06–FR-08. Kod: `Application/Exams/` (`ExamService`, `AssignmentService`, `ExamRules`), `Api/Controllers/ExamsController.cs`.

| Uç | Yetki | Not |
|---|---|---|
| `GET /api/exams` | giriş yapmış | Admin hepsini; Reviewer ve Candidate yalnızca atandığı sınavları görür |
| `GET /api/exams/{id}` | giriş yapmış | Atanmadığı sınav 404 (var olduğu bilgisi verilmiyor) |
| `POST /api/exams` · `PUT/DELETE /api/exams/{id}` | Admin | `{name, type, durationMinutes, windowStartAt, windowEndAt, retentionDays?}` |
| `GET/POST /api/exams/{id}/questions` | Admin | `{text, options[], correctOptionIndex, order?}`; `order` yoksa sona eklenir |
| `PUT/DELETE /api/questions/{id}` | Admin | Sıralama `PUT` ile `order` alanından |
| `GET/POST /api/exams/{id}/assignments` | Admin | `{userId, role: Candidate/Reviewer}` |
| `DELETE /api/assignments/{id}` | Admin | |

`GET /api/exams/{id}/assignments` kartta yok; E6'daki atama ekranı için eklendi.

**Sınav yanıtı (`ExamSummary`):** `latestStartAt` (= pencere bitişi − süre), `questionCount` ve yalnızca adaya dönen `attemptUsed` (GAB 3.3.1: aday listede pencereyi, son başlangıç zamanını ve hakkını görür). Sorular ve doğru seçenek bu yanıtta hiç yok.

**Doğru seçenek adaya gitmiyor.** Doğru seçenekli soru listesi yalnızca Admin'e açık. Adaya sorular E4'teki oturum ucundan, doğru seçeneği olmayan ayrı bir DTO ile gitmeli.

**Kurallar `ExamRules` içinde (veritabanısız, birim testli):**

| Kural | Değer |
|---|---|
| Son başlangıç zamanı | `WindowEndAt − DurationMinutes`; pencere sınav süresinden kısa olamaz |
| Başlatma izni | `ExamRules.CanStart(exam, assignment, now)` → `null` ya da `NotAssigned` / `AttemptUsed` / `WindowNotOpen` / `TooLate`. **E4'teki oturum başlatma ucu bu fonksiyonu kullanmalı**, kuralı ikinci kez yazmamalı |
| Süre | 1–600 dk |
| Saklama süresi | 1–3650 gün, verilmezse 30 (GAB veri yaşam döngüsü) |
| Soru | Metin 1–2000 karakter; 2–10 seçenek, her biri 1–500 karakter; doğru seçenek aralıkta |
| Zamanlar | UTC'ye çevrilerek saklanıyor (K-15) |

**Oturum başlamış sınav kilitli.** Sınavda tek bir oturum bile varsa sınav düzenlenemiyor, silinemiyor, soru eklenemiyor, düzenlenemiyor ve silinemiyor (409). Aksi hâlde adayların bir kısmı eski sorularla, bir kısmı yenileriyle sınava girmiş olur ve verilen cevaplar anlamsızlaşır. Kartta yok; veri bütünlüğü için eklendi.

**Atama kuralları.** Atama rolü kullanıcının rolüyle aynı olmalı (aday hesabı değerlendirici olarak atanıp başka adayların kanıtlarını göremesin). Pasif kullanıcı atanamıyor. Aynı kullanıcı aynı sınava ikinci kez atanınca 409 (benzersiz indeks, `IAppDbContext.IsUniqueViolation`). Sınava girmiş adayın ataması kaldırılamıyor (409).

**Swagger.** Yalnızca Development'ta: `http://localhost:5080/swagger`. Sağ üstteki **Authorize** düğmesine `/api/auth/login` yanıtındaki `accessToken` yapıştırılınca uçlar denenebiliyor. Controller'lardaki `///` açıklamaları Swagger'da görünüyor (`GenerateDocumentationFile`).

**Örnek veri.** Kartın istediği örnek sınav A1'deki `DevDataSeeder`'da zaten var: 3 soruluk Genel Yetenek sınavı, iki aday ve değerlendirici atanmış.

**Değerlendirici için sonraki kartlar.** "Değerlendirici yalnızca atandığı sınavı görür" kuralı burada sınav listesi için uygulandı. A4'teki inceleme uçları da aynı kontrolü yapmalı: `ExamAssignments`'ta `(ExamId, UserId, Role = Reviewer)` kaydı.

---

## K-24 · Oturum durum makinesi ve sınav akışı (E4)

FR-09, FR-26, GAB 3.4.4. Kod: `Domain/Sessions/SessionStateMachine.cs`, `Application/Sessions/` (`SessionService`, `SessionTimekeeper`), `Api/Controllers/SessionsController.cs`.

**Durum yalnızca durum makinesinden değişir.** `session.TransitionTo(SessionState.X)`; tabloda olmayan geçiş `InvalidSessionTransitionException` fırlatır, API bunu 409 ProblemDetails'e çevirir. `session.State = ...` diye doğrudan atama yapmayın (testlerde kurulum hariç). Tablo GAB 3.4.4 ile birebir; `SessionStateMachineTests` her durum çiftini sınıyor. Y2'deki `AgentPairing → IdentityVerification` geçişi de artık buradan.

| Uç | Yanıt |
|---|---|
| `POST /api/exams/{examId}/sessions` | 201 `{sessionId, state}` yeni oturum (ConsentPending) · 200 adayın açık oturumu varsa aynısı · 404 atanmamış · 409 pencere dışında / hak kullanılmış (Türkçe `detail`) |
| `GET /api/sessions/{id}` | `{id, examId, examName, state, durationMinutes, startedAt, endsAt, serverTime, questions[], answers[], lastSeq}` |
| `POST /api/sessions/{id}/answers` | `{questionId, selectedOption, seq, clientTime}` → 201 kaydedildi · 200 aynı seq tekrar geldi · 400 · 409 süre doldu / durum uygun değil |
| `POST /api/sessions/{id}/submit` | 204 · 409 zaten teslim edildi / sınav başlamadı |

Hepsi yalnızca `Candidate` ve yalnızca kendi oturumu (K-20); her istekte IP kontrolü (`SessionIpGuard`, FR-22).

**Süre ve oturum hakkı `InProgress`'e geçişte başlar.** `StartedAt = şimdi`, `EndsAt = şimdi + süre` (sunucu saati), `ExamAssignment.AttemptUsedAt = şimdi`. Böylece rızayı reddeden adayın hakkı tüketilmiyor (FR-10) ve risk gerekçelerindeki "12. dakikada" sayımı (K-17) aynı andan başlıyor. Rıza, eşleştirme ve doğrulama adımları süreye dahil değil. Başlatma kuralları E3'teki `ExamRules.CanStart`'tan (K-23).

**Cevaplar.** Her gönderim ayrı satır; bir soru için en yüksek `seq` geçerli (geç gelen eski cevap yenisinin üzerine yazamıyor). Aynı `seq` aynı cevapla tekrar gelirse 200 ve yeni kayıt yok; farklı cevapla gelirse 409. `selectedOption: null` cevabı temizler. Soru oturumun sınavına ait olmalı (S-6). Süre dolduktan sonra gelen cevap, otomatik teslim görevi henüz çalışmamış olsa da reddediliyor. `clientTime` yalnızca kayıt için.

**Sorular** yalnızca `InProgress`'te dönüyor, doğru seçenek olmadan. `PermissionPending`'de sorular gizli ve cevap kabul edilmiyor (FR-17).

**Otomatik teslim ve bağlantı kesintisi (`SessionTimekeeper`, 5 sn'de bir).**
- `EndsAt` geçen ve süren (`InProgress`, `PermissionPending`, `Disconnected`) oturum `Completed` olur; `EndedAt = EndsAt` (FR-26: sunucudaki cevaplarla teslim).
- `InProgress` oturumdan **30 sn** istek gelmezse (`LastSeenAt`) oturum `Disconnected` olur; `DisconnectedAt = LastSeenAt`. Süre işlemeye devam eder.
- `Disconnected` iken gelen cevaplar `Unmonitored = true` ("izlenmeyen sürede verildi", FR-09).
- Ayar: `Sessions:TimekeeperEnabled` (testlerde kapalı), `Sessions:TimekeeperIntervalSeconds`.

**Eşzamanlılık.** Teslim, otomatik teslim, cevap ve olay aynı oturum satırını kilitliyor (K-18); aynı anda gelseler de sırayla işleniyor.

**Diğer kartların çağıracağı geçişler:**

| Kart | Ne zaman | Çağrı |
|---|---|---|
| A3 | Rıza verildi / reddedildi | `session.TransitionTo(AgentPairing)` / `TransitionTo(Cancelled)` (iptalde hak tüketilmiyor) |
| A3 | İlk doğrulama başarılı | `SessionService.BeginExamAsync(sessionId)`: süreyi ve hakkı başlatır |
| A3 | Kesinti sonrası doğrulama başarılı | `SessionService.ResumeAfterReconnectAsync(sessionId)`: `Disconnected → InProgress` ve kesinti süresiyle `CONNECTION_LOST` olayı |
| A3 | Kayıt fotoğrafı yoksa sınav başlamaz (FR-04) | A3'te oturum rızası adımında yapıldı (K-27); `StartAsync` değişmedi. E5a'da aday önce fotoğraf yüklemeli |
| A3/A5 | Biyometrik rıza sınav öncesinde (eşleştirme, doğrulama) ya da sınav sırasında geri alındı | `TransitionTo(Cancelled)` + denetim kaydı (FR-05). Eşleştirme ve doğrulama adımı K-62'de eklendi (S-23) |
| S4 | Kamera/mikrofon izni kaldırıldı / verildi | `SessionService.RevokePermissionAsync` / `RestorePermissionAsync`; uç `POST /api/sessions/{id}/permission` (K-30) |
| Y4 | Ajansız / göstergeli devam | `TransitionTo(IdentityVerification)` + `Flags` |
| A4 | Değerlendirici kararı | `TransitionTo(Decided)` |

**Önyüz (S3) için.**
- Kalan süre `endsAt − (serverTime + yerel geçen süre)` ile hesaplanmalı, istemci saatiyle değil.
- Sınav sürerken `GET /api/sessions/{id}` **en geç 10 sn'de bir** çağrılmalı (S4'teki kamera kareleri gelince bu doğal olarak sağlanır). 30 sn istek gelmezse oturum `Disconnected` sayılıyor.
- Sayfa yenilenince `answers` ve `lastSeq` ile kaldığı yerden devam edilir; yeni `seq` = `max(yerel seq, lastSeq) + 1`.
- Bağlantı geri gelince önce IndexedDB kuyruğu gönderilmeli (`Disconnected` iken; cevaplar işaretlenir), sonra yeniden doğrulama (A3).
- 409 yanıtlarındaki `detail` adaya gösterilebilir.

**Uzun kesinti (S-13).** Ayrı olay türü eklenmedi; kesinti `CONNECTION_LOST` olarak süresiyle yazılıyor ve süre çarpanı (K-17) uzun kesintiyi ağırlaştırıyor. 5 dakika üstü için ayrıca ağırlık gerekirse `riskconfig.json`'da pilot oturumda ayarlanır.

**Açık konu (S-16).** Rıza, eşleştirme veya doğrulama adımında takılı kalıp son başlangıç zamanını kaçıran oturum açık kalıyor (süre başlamadığı için otomatik teslim yok). Aday yeniden başlamaya çalışınca 409 "son başlangıç zamanı geçti" alıyor. Bu oturumların raporda nasıl görüneceğine A4'te karar verilmeli. *A4'te: listede ve raporda `NotStarted` ("başlamadı") olarak görünüyorlar, karar verilemiyor; durum makinesi değişmedi (K-31).*

---

## K-25 · Ağ göstergeleri, ajansız ve göstergeli devam, kurulum paketi (Y4)

FR-12, FR-20, FR-23 (İstenen), FR-35, FR-36, GAB 3.3.1, UC-08 4a/4b.

### Ağ göstergeleri (ajan)

| Kural | Gerekçe |
|---|---|
| Etkin (Up) VPN/TUN/TAP bağdaştırıcıları `VPN_PROXY` "VPN bağdaştırıcısı"; ad ya da açıklamada `TAP`, `TUN`, `VPN`, `Tunnel` (tam kelime) veya bilinen marka (Wintun, WireGuard, OpenVPN, NordLynx, AnyConnect, GlobalProtect, Fortinet, Cloudflare WARP …); Windows'un kendi VPN bağlantıları (PPP) | Kart: NetworkInterface API. Hyper-V vEthernet, WSL, Docker, VirtualBox Host-Only ve VMware VMnet bağdaştırıcıları eşleşmiyor (denendi) |
| Sistem vekil sunucu: kullanıcı ayarı (WinINet), PAC betiği ve bilgisayar geneli WinHTTP vekili ayrı ayrı `VPN_PROXY` | Kart. "Ayarları otomatik algıla" (WPAD) Windows'ta varsayılan açık; gösterge sayılmıyor |
| Bilinen VPN uygulamaları `forbidden-apps.json`'da `"type": "VPN_PROXY"` ile (OpenVPN, WireGuard, NordVPN, ProtonVPN, ExpressVPN, Cloudflare WARP, Windscribe, Psiphon, Tor) | Ayrı bir liste dosyası yerine aynı dosya; yazılım eklemek için yeniden derleme gerekmiyor |
| Ağ denetimi süreç taramasıyla aynı aralıkta (`ProcessScanIntervalSeconds`, 15 sn) | GAB 3.3.3; ölçüm tek çekirdeğe göre %0,5 |
| `VPN_PROXY` kaynağı `Network` (EventCatalog) | Ortak olay listesi; ajandan ya da IP bloğundan gelmesi fark etmiyor |

### Durum ve devam uçları (API)

- `GET /api/sessions/{id}/agent`: `{ state, paired, agentActive, lastSignalAt, indicators[{ type, name, message, fix }], canContinueIndicated, canContinueWithoutAgent }`. Göstergeler son geçerli sinyalden; hipervizör bilgisi listede yok (UC-08 4b). Neden ve çözüm metni sunucuda üretiliyor (`IndicatorAdvice`).
- `POST /api/sessions/{id}/agent/continue { mode: "noAgent" | "indicated", reason }`: 200 `{ state: "IdentityVerification" }` · 400 geçersiz mod ya da boş/2000 karakterden uzun gerekçe · 404 · 409.
- İki uç da yalnızca aday ve yalnızca kendi oturumu (K-20); her istekte IP kontrolü (FR-22).

| Kural | Gerekçe |
|---|---|
| Devam yalnızca `AgentPairing` durumunda; geçiş `TransitionTo(IdentityVerification)` | K-24 |
| `noAgent`: ajan çalışıyorsa 409. Ajan eşleşmiş ve son 30 sn içinde sinyal göndermişse (ilk sinyal gelene kadar eşleşme anı sayılıyor) "çalışıyor" | Ajansız devam, cihaz denetimini kapatmanın yolu olmasın |
| `indicated`: son geçerli sinyalde engelleyici gösterge yoksa 409 | Göstergesiz oturum zaten kendiliğinden geçiyor (K-21) |
| Gerekçe `ExamSession.ContinueJustification`'a; `Flags += NoAgent` ya da `Indicated` | Kart. İşaretli oturum risk skorundan bağımsız incelemeye düşüyor (K-24, FR-12) |
| `noAgent` sonrası ajanın anahtarı geçersiz; sinyal kabul edilmiyor, `AGENT_SIGNAL_LOST` yazılmıyor | FR-12: ajansız oturumda cihaz ve ağ denetimi yapılmıyor |
| `indicated` sonrası ajan çalışmaya devam ediyor; yeni göstergeler olay oluyor | FR-20 |
| Denetim kaydı: `session.continue_no_agent` / `session.continue_indicated`; aktör aday, hedef oturum; `NewValue` = `{ mode, reason, indicators[{type,name}] }` | FR-35 (K-10) |
| Gösterge giderilince (ör. uygulama kapatılınca) sonraki temiz sinyalde oturum kendiliğinden geçiyor | Çözüm adımının işe yaraması için; aday gerekçe yazmak zorunda değil |

### IP blok listesi (FR-23, İstenen)

- `api/src/AIGuard.Api/vpn-ip-blocks.json` (`VpnIpBlocks:Blocks[{ Cidr, Label }]`), compose'da container'a salt okunur bağlı. Bozuk CIDR varsa API açılmıyor.
- `SessionIpGuard` oturumun ilk IP'sini ve her yeni IP'yi bloklarla karşılaştırıyor; eşleşirse `VPN_PROXY` `{ name: label, detail: "IP bloğu <cidr>", ip }`. Ajansız oturumda da çalışıyor.
- Repodaki liste yalnızca belgelendirme bloklarını içeriyor (RFC 5737, RFC 3849). Gerçek listenin kaynağı ekip kararı (S-18).

### Kurulum paketi

- `agent/scripts/publish-windows.ps1 -ApiBaseUrl … -AllowedOrigins …` → `agent/dist/windows/aiguard-agent.exe`: self-contained, tek dosya (yaklaşık 45 MB). `appsettings.json`, `forbidden-apps.json` ve kurumun ayarları (`deployment.json`) exe'nin içinde.
- Ajan ayarları exe'nin klasöründen okuyor (`ContentRootPath = AppContext.BaseDirectory`); İndirilenler'den çift tıklanınca da çalışıyor.
- Aday için iki adım: indir, çalıştır (SmartScreen onayı hariç; GAB 3.3.1 en fazla üç). Eşleştirme sınav sayfasından. Kılavuz: `docs/ajan-kurulum-windows.md`.
- Exe imzasız; SmartScreen "Windows bilgisayarınızı korudu" uyarısı veriyor. Kod imzalama sertifikası kapsam dışı.

---

## K-26 · Şifreleme ve kanıt deposu

Şifreli alanların hepsi tek sınıftan geçiyor: `IFieldEncryptor` (Application), uygulaması `AesGcmFieldEncryptor` (Infrastructure). Y2'deki ajan oturum anahtarı ve A5'teki işlemler de bunu kullanmalı; başka bir şifreleme kodu yazılmamalı.

| Kural | Gerekçe |
|---|---|
| AES-256-GCM; çıktı nonce (12 bayt) + etiket (16 bayt) + şifreli veri | GCM hem gizlilik hem bütünlük sağlıyor; değiştirilen veri açılmıyor |
| Her şifrelemede yeni rastgele nonce | Aynı anahtarla nonce tekrarı GCM'nin güvenliğini bozuyor |
| Her çağrıda bir bağlam (associated data) veriliyor: `face-template:{userId}`, `evidence:{storageKey}` | Bir adayın şifreli vektörü başka bir adayın satırına kopyalansa bile açılmıyor. Yeni şifreli alan eklenirken kaydın sahibini içeren bir bağlam seçilmeli |
| Anahtar `EVIDENCE_ENCRYPTION_KEY` (Base64, 32 bayt); ortam değişkeni veya user-secrets | Koda gömülü yedek anahtar yok. Değişken adı E1b'de kanıt kareleri için konmuştu; aynı anahtar yüz vektörleri için de kullanılıyor |
| Anahtar ilk kullanımda okunuyor, açılışta değil | Anahtarı olmayan bir geliştiricinin bilgisayarında API yine açılıyor, yalnızca biyometrik uçlar hata veriyor. Docker Compose ve CI değişkeni zaten zorunlu tutuyor |
| `KeyVersion` şimdilik hep 1; bilinmeyen sürüm reddediliyor | Anahtar değiştirmek gerekirse eski anahtar sürüm numarasıyla eklenecek |

**Kanıt kareleri:** `IEvidenceStore` / `FileEvidenceStore`. Kare şifrelenip `EVIDENCE_STORAGE_PATH` klasörüne yazılıyor (varsayılan: uygulama klasöründe `data/evidence`; Docker'da `evidence` volume'u). Dosya adını sunucu üretiyor (`{guid}.bin`); silmede ad biçimi kontrol ediliyor, `../` ile klasör dışına çıkılamıyor. Kaydı veritabanına yazılamayan dosya geri siliniyor. Okuma A4'te kısa ömürlü imzalı bağlantıyla eklendi (K-31); süresi dolanlar A5'teki günlük saklama görevinde siliniyor (K-32).

---

## K-27 · Kayıt fotoğrafı ve sınav başı doğrulama

*K-54'te değişti (30 Kasım): kayıt fotoğrafını aday değil yönetici yüklüyor (`POST /api/users/{id}/photo`); aday yalnızca biyometrik açık rızayı veriyor (`POST /api/me/biometric-consent`). Aşağıdaki `POST /api/me/photo` kaldırıldı; diğer kurallar aynı.*

A3'ün akışı (FR-04, FR-05, FR-10, UC-12):

1. `POST /api/me/photo` (multipart: `photo`, `consent`, `consentTextVersion`). Ayrı açık rıza ve güncel metin sürümü zorunlu. Fotoğraf görüntü servisine (`/internal/face/enroll`) gidiyor, dönen 512 boyutlu vektör şifrelenip `ReferenceFaceTemplate`'e yazılıyor. Fotoğraf hiçbir yere kaydedilmiyor.
2. `POST /api/sessions/{id}/consent` (`accepted`, `textVersion`). Kabulde kayıt fotoğrafı yoksa 409 (FR-04), varsa oturum `AgentPairing`'e geçiyor. Rette oturum `Cancelled` oluyor ve hak tüketilmiyor (FR-10).
3. `POST /api/sessions/{id}/verify` (multipart: 3–5 kare, `frames`). Oturum `IdentityVerification` veya `Disconnected` durumunda olmalı. Görüntü servisi (`/internal/face/verify`, `docs/contracts.md` 4. bölüm) canlılık ve benzerlik skoruyla birlikte `passed` ve başarısızsa `reason` dönüyor.
   - Başarılıysa oturum E4'e devrediliyor: ilk doğrulamada `SessionService.BeginExamAsync` (süre ve hak başlar), kesintiden dönüşte `ResumeAfterReconnectAsync` (süre baştan başlamaz, kesinti `CONNECTION_LOST` olarak yazılır). Süre dolmuşsa devam edilmiyor (409).
   - Başarısızsa oturum olduğu adımda kalıyor. `VERIFICATION_FAILED` olayı (ayrıntıda `reason` ve skorlar) ve ilk kare kanıt olarak kaydediliyor; yanıtta "Canlı yüz algılanamadı" ya da "Kimlik doğrulanamadı" ve "yeniden deneyin / destek talep edin" mesajı var.
4. `DELETE /api/me/biometric-consent`: rıza kayıtları kapatılıyor, vektör siliniyor, durum makinesinin izin verdiği açık oturumlar (rıza adımı ve sınav sırası) iptal ediliyor (FR-05, S-23).

| Kural | Gerekçe |
|---|---|
| Geçti/kaldı kararı görüntü servisinin (`passed`); API skorları ve sonucu `Verification`'a yazıyor | S-19 kararı: eşikler tek yerde, vision'ın `config.yaml` dosyasında dursun; D2'deki eşik betiği ve D6 sonucu yalnızca orayı değiştirsin |
| `reason`: `LIVENESS_FAILED`, `NO_FACE` ve çözülemeyen kare (`INVALID_IMAGE`) → "Canlı yüz algılanamadı"; `IDENTITY_MISMATCH`, `MULTIPLE_FACES` ve tanınmayan neden → "Kimlik doğrulanamadı" | UC-12 4a/4b'deki iki mesaj; ayrıntı yalnızca olay kaydında. Tanınmayan neden de ret sayılıyor, günlüğe uyarı düşüyor |
| Kayıtta reddedilen fotoğrafın nedeni adaya çözümüyle dönüyor (`NO_FACE`, `MULTIPLE_FACES`, `FACE_TOO_SMALL`, `IMAGE_TOO_BLURRY`, `INVALID_IMAGE`) | S2: her hatada neden ve çözüm. Kodlar `FaceIssue` sınıfında tek yerde |
| Vision'dan gelen yanıt iki gruba ayrılıyor: adayla ilgili sonuç (yukarıdaki kodlar, `passed=false`) ve servis/sözleşme sorunu (bağlantı hatası, 401, 503, `VALIDATION_ERROR`, tanınmayan hata kodu, eksik ya da aralık dışı alan). İkincisi 503; deneme, olay ve kanıt karesi yazılmıyor | Bizim isteğimizdeki ya da servisteki bir hata adayın hanesine geçmesin |
| Kayıtta dönen vektör 512 boyutlu, sonlu ve birim uzunlukta (±0,01) olmalı; değilse saklanmıyor | Sözleşme L2 ile normalize vektör istiyor; normalize olmayan vektörle sonraki benzerlikler sessizce bozulur |
| Vision sorunları günlüğe yalnızca uç, HTTP durumu ve hata koduyla yazılıyor; görüntü, vektör ve skor yazılmıyor | Entegrasyonda sorun ayırt edilebilsin (anahtar uyuşmazlığı, modeller yüklenmedi, sözleşme kayması); KVKK |
| Görüntü servisi çağrısı oturum kilidi dışında yapılıyor, sonuç kilit altında durum yeniden kontrol edilerek yazılıyor | Çağrı birkaç saniye sürebilir; bu sırada oturuma gelen olaylar beklemesin. Eşzamanlı iki denemede ikincisi birincinin sonucunu görüyor |
| İki deneme arasında en az 5 sn (`VerificationCooldownSeconds`); deneme sayısı sınırı yok | GAB adayın tekrar deneyebilmesini istiyor; bekleme süresi görüntü servisini yormayı ve hızlı fotoğraf denemelerini engelliyor |
| Doğrulama aşamasından sonra kayıt fotoğrafı değiştirilemiyor | Aday sınavın ortasında başka birinin fotoğrafını yükleyip yeniden girişte onunla doğrulanamasın |
| Rıza geri alınınca rıza adımındaki ve süren oturumlar iptal ediliyor; geçiş `TransitionTo(Cancelled)` | FR-05, K-24. Rıza adımında hak kullanılmadığı için aday yeniden başlayabiliyor. Eşleştirme ve doğrulama adımı için tabloda geçiş yok (S-23) |
| Görüntüler JPEG, PNG ve WebP imzasına bakılarak kabul ediliyor (fotoğraf 5 MB, kare 1 MB, 3–5 kare) | İstemcinin bildirdiği Content-Type'a güvenilmiyor. Çok parçalı gövde diske tamponlanmıyor, ham görüntü geçici dosyaya da yazılmıyor |
| Rızada `accepted` alanı zorunlu | Eksik alan varsayılan `false`'a düşüp oturumu iptal etmesin |

**Gerçek servisle sözleşme testi.** `VisionContractTests`, A3'ün istemcisini çalışan vision'a karşı sınıyor: yanlış anahtar, yüzsüz fotoğraf, yüzsüz kareler ve isteğe bağlı olarak gerçek bir yüz (birim vektör, kendisiyle yüksek benzerlik). `VISION_CONTRACT_URL` ve `VISION_SERVICE_KEY` verilmezse atlanıyor; çalıştırma adımı README'de. D2 birleşmeden ve eşik değiştirildikten sonra çalıştırılmalı.

**Durum geçişleri E4'ten (K-24).** Rızada `TransitionTo(AgentPairing / Cancelled)`, başarılı doğrulamada `BeginExamAsync` / `ResumeAfterReconnectAsync`. Deneme kaydı kendi işleminde yazılıyor, devir ayrı işlemde (`ResumeAfterReconnectAsync` kendi işlemini açıyor); arada ikinci bir deneme bekleme süresine takılıyor. Oturum hakkı kontrolü E4'teki oturum başlatmada (`ExamRules.CanStart`), burada tekrarlanmıyor.

**Kayıt fotoğrafı kontrolü (FR-04)** oturum rızası adımında yapılıyor: fotoğraf yoksa rıza 409 alıyor ve oturum `ConsentPending`'de kalıyor. Bu yüzden E4'teki `StartAsync`'e ayrıca kontrol eklenmedi.

**Yetki:** Uçlar yalnızca `Candidate` rolüne açık (K-20). Oturum uçlarında aday yalnızca kendi oturumunu görüyor; başkasının oturumuna 404. Diğer oturum uçları gibi her istekte IP kontrolü var (`SessionIpGuard`, FR-22). Fotoğraf ve rıza uçları kimliği JWT'den alıyor, istekte kullanıcı kimliği yok.

---

## K-28 · Görüntü servisinin model ve paket seçimi (D1)

GAB 3.3.5'teki model listesi aynen korunuyor: OpenCV, MediaPipe, YOLO nano, Silent-Face-Anti-Spoofing, ArcFace, Silero VAD. Değişen yalnızca modellerin nasıl çalıştırıldığı. Kod: `vision/app/models/` (her model ortak bir arayüzün arkasında, GAB 3.3.4).

| Model | Dosya | Kaynak | Çalıştırma | Lisans |
|---|---|---|---|---|
| MediaPipe Face Landmarker | `face_landmarker.task` (float16) | Google, `storage.googleapis.com/mediapipe-models` | mediapipe | Apache-2.0 |
| ArcFace, MobileFaceNet @ WebFace600K | `w600k_mbf.onnx` | InsightFace `buffalo_s` (v0.7); indirilen kopyanın sha256'sı resmî zip'tekiyle aynı | onnxruntime | Yalnızca ticari olmayan araştırma (InsightFace) |
| Silent-Face-Anti-Spoofing: MiniFASNetV2 (ölçek 2.7) ve MiniFASNetV1SE (ölçek 4.0) | `MiniFASNetV2.onnx`, `MiniFASNetV1SE.onnx` | Orijinal `.pth` dosyalarından dönüştürüldü (`2.7_80x80_MiniFASNetV2.pth`, `4_0_0_80x80_MiniFASNetV1SE.pth`, commit `b6d5f04`) | onnxruntime | Apache-2.0 (depo); ağırlıklar için ayrı lisans belirtilmemiş |
| YOLO11n (COCO) | `yolo11n.onnx` | Ultralytics `yolo11n.pt` (v8.4.0), 640, opset 17 | onnxruntime | AGPL-3.0 (ağırlıklar dahil) |
| Silero VAD | `silero_vad.onnx` (v6.2.3) | snakers4/silero-vad | onnxruntime | MIT |

Çalışma zamanı paketleri: `numpy`, `onnxruntime`, `mediapipe`, `opencv-contrib-python` (tek opencv paketi; mediapipe bu adı istiyor) ve ses çözme için `av` (PyAV, D5, K-51). `torch`, `torchvision`, `ultralytics`, `uniface` ve `silero-vad` servise girmiyor.

**D1 kartından sapmalar**

| Kartta | Uygulamada | Neden |
|---|---|---|
| insightface | ArcFace ONNX + onnxruntime | insightface PyPI'da yalnızca kaynak dağıtımı; Windows'ta C++ derleyicisi istiyor. Aynı ağırlık ve aynı ön işleme (uniface ile kosinüs ≥ 0,999999) |
| ultralytics | YOLO11n ONNX + onnxruntime | torch ve polars yaklaşık 1 GB ekliyordu; ultralytics `opencv-python`, mediapipe `opencv-contrib-python` istediği için iki opencv aynı `cv2`'yi yazıyordu; AGPL'li kütüphane kodu servise girmiyor. Ağırlıklar yine AGPL-3.0 |
| Yüz bulucu | Yüz kutusu ve 5 nokta MediaPipe'tan; RetinaFace yok | MediaPipe zaten çalışıyor; ikinci bir bulucu boş karede bile ~150 ms ekliyordu |
| Silent-Face | İki model (MiniFASNetV2 + MiniFASNetV1SE), orijinal ağırlıklardan bizim ürettiğimiz ONNX; skor orijinal `test.py`'deki gibi | Başkasının dönüştürdüğü dosyanın kaynağı belirsizdi. Her modelde PyTorch ile ONNX çıktısı 7 girdide aynı (atol 1e-4, rtol 0); skor 24 kutuda `test.py` hesabıyla aynı (fark < 1e-6) |
| ArcFace | MobileFaceNet (`w600k_mbf`, 13 MB) | Hız. D2'deki LFW ölçümü yetersiz çıkarsa ResNet50'ye (`w600k_r50`, 166 MB) geçilir |

**Ön işleme (orijinallerle karşılaştırıldı)**

- Görüntüler BGR uint8 olarak geliyor; her model kendi dönüşümünü yapıyor.
- ArcFace: 5 noktayla Umeyama benzerlik dönüşümü, 112×112, RGB, (x − 127,5) / 127,5, L2 normalize.
- Silent-Face: her model yüz kutusunu kendi ölçeğiyle (V2 2.7, V1SE 4.0) büyütüp görüntünün içine kaydırıyor (`CropImage`), 80×80, BGR, 0–255, normalizasyon yok. İki modelin softmax'ı toplanıyor; skor gerçek yüz sınıfının (1. sınıf) toplamdaki payı (`test.py`: `prediction[0][1] / 2`).
- YOLO11n: 640 letterbox (dolgu 114), RGB, /255; yalnızca 67. sınıf (cell phone); güven 0,25, NMS IoU 0,7 (Ultralytics varsayılanları).
- Silero: 512 örneklik pencereler, önüne önceki pencerenin son 64 örneği ekleniyor, durum her istekte sıfırlanıyor (S-20: servis durumsuz).

**Model dosyaları**

- Repoya girmiyor (`/vision/models/`, `.gitignore`).
- `scripts/download_models.py` üç dosyayı indirip sha256'larını doğruluyor.
- `scripts/export_models.py` üç ONNX'i ayrı bir ortamda (`requirements-export.txt`) üretiyor; aynı sürümlerle her seferinde aynı dosya çıkıyor.
- Docker imajında iki betik derleme aşamasında çalışıyor (`vision/Dockerfile`, `models` aşaması); torch son imaja girmiyor. Container iç ağda olduğu için çalışırken model indirilemez.
- Dosyalar yoksa servis açılıyor ve uçlar 503 `MODELS_NOT_READY` dönüyor (CI'da durum bu). Modeller açılışta, işçi başına bir kez yükleniyor.

**Sınırlılıklar ve sonraki kartlara notlar**

- Silent-Face modelleri orijinalde başka bir yüz bulucunun kutusuyla eğitildi; biz MediaPipe noktalarının kutusunu kullanıyoruz (alından daha dar). Etkisi D6'daki canlılık ölçümünde görülmeli.
- Yaw ve pitch MediaPipe dönüşüm matrisinden hesaplanıyor. **İşaret D4'te doğrulandı:** `yaw > 0` aday kendi soluna dönmüş (aynalanmamış karede burun görüntünün sağına kaymış), `pitch > 0` aşağı bakıyor. Yöntem: 600 LFW yüzünde yaw ile burun ucunun göz ortasına göre yatay kayması (göz arası mesafeye bölünmüş) arasındaki korelasyon +0,89; pitch ile burun ucunun gözler–ağız arasındaki dikey konumu arasındaki korelasyon +0,86 (|yaw| > 15° olan yüzlerde kaymanın ortalaması −0,26 / +0,29). Kamerayla da doğrulandı (`scripts/try_frame.py --preview`, ekran kaydıyla eşleştirildi): kendi soluna dönüşte yaw +56…+60, sağına −52…−57, aşağı bakışta pitch +21…+24, yukarı −19…−44. Kareler aynalı değil: try_frame ham kamera görüntüsünü, tarayıcı (`web/src/features/exam/mediaCapture.ts`) gizli bir `<video>`'dan dönüşümsüz `drawImage` ile alıyor; `CameraView.css`'teki `scaleX(-1)` yalnızca adaya gösterilen önizlemede. Kural mutlak değerle çalıştığı için işaret sonucu değiştirmiyor.
- **D4 kamera denemesinden notlar:** (1) |yaw| ≈ 50–60°'de MediaPipe yüzü yer yer kaybediyor (faceCount 1 → 0 → 1); sağa dönüşte art arda üç kayıp `GAZE_AWAY` yerine `FACE_MISSING` üretti. **2. parçada (api)** tekil bir "yüz yok" ölçümü bakış serisini bozmamalı, sürdürmeli; yoksa başını çok çeviren aday iki kuralın arasından kayabilir. (2) Kamera adayın hafif solundayken dinlenmede yaw −3…−6; **D3 protokolünde kamera ortalanmalı.** (3) Kulağa yakın tutulan telefon kaçtı (skor 0,00); arka plandaki siyah bir stand 0,37 aldı ve 0,5 eşiği eledi; elde tutulan cam şişe 0,01–0,03. **Deney 2'de** yüze yakın telefon ayrı bir koşul olarak ölçülmeli ve baş dönüklüğünde `GAZE_AWAY`/`FACE_MISSING` karışması raporlanmalı.
- InsightFace ağırlıkları ticari kullanıma kapalı; proje araştırma amaçlı olduğu için uygun, raporda belirtilmeli.
- `VISION_WORKERS` ve onnxruntime iş parçacığı sayısı D1 benchmark'ında belirlenecek. Şimdilik bir işçi; onnxruntime her işçide varsayılan olarak bütün çekirdekleri kullanıyor. **Sonuç (`docs/benchmark-D1.md`):** üç kart hedefi de tek iş parçacığıyla geniş payla karşılanıyor (p95: yüz/kafa yönü 10 ms, eşleştirme 22 ms, telefon 82 ms); varsayılan iş parçacığı ayarı oturumlar arası çekişme yüzünden doğrulama zincirinde p95'i 26 ms'den 114 ms'ye çıkardığı için `VISION_ORT_THREADS=1` ve teorik hesaba göre 25 adaya kadar 2, 50 adaya kadar 4 işçi öneriliyor. **H3'te ölçüldü (`docs/deney3/README.md`):** 50 adayda 4 işçi 1 kare/sn'de yetiyor, 2 kare/sn'de yetmiyor (darboğaz vision işçileri). Varsayılan `VISION_WORKERS=2`, `VISION_ORT_THREADS=1` (her işçi ~600 MB). H3'ün 50 adaylık senaryosunda .env'de VISION_WORKERS=4 yapılmalı (A6).
- Docker imajı Debian slim'de dört sistem paketi istiyor: `libgl1` ve `libglib2.0-0` (opencv-contrib-python), `libegl1` ve `libgles2` (mediapipe'ın `libmediapipe.so` dosyası; GPU kullanılmasa da yüklenirken bağlanıyor). İmaj derlenirken modeller bir kez yükleniyor (duman testi); kütüphane eksikse derleme orada duruyor.

---

## K-29 · Yüz doğrulama kuralları ve eşikleri (D2)

Görüntü servisinin `/internal/face/enroll` ve `/internal/face/verify` uçlarının kararları. Kod: `vision/app/face_service.py`, `vision/app/images.py`; istek ve yanıtlar `docs/contracts.md` (v0.3) 3. ve 4. bölüm. Geçti/kaldı kararının vision'da, eşiklerin yalnızca `vision/config.yaml`'da olması K-27 ve S-19'dan geliyor.

**Doğrulama (verify) karar kuralları**, sırayla:

| # | Kural | Gerekçe |
|---|---|---|
| 1 | Karelerden biri çözülemezse tüm istek 422 `INVALID_IMAGE`; hiçbir model çalışmıyor | Bozuk kamera görüntüsü; api bunu adayın denemesi sayıyor (K-27) |
| 2 | Herhangi bir karede 2 ya da daha fazla yüz varsa `MULTIPLE_FACES`, diğer kareler temiz olsa bile | Kameraya ikinci kişinin girmesi bir uyarı işareti; ortalamada kaybolmamalı |
| 3 | Tam bir yüz bulunan kareler "kullanılabilir". Sayısı kare sayısının yarısından azsa `NO_FACE` (3 karede en az 2, 4'te 2, 5'te 3) | Tek bir iyi kareye dayanarak karar verilmesin |
| 4 | 2. ve 3. durumda skorlar 0, `framesUsed` kullanılabilir kare sayısı | A3 istemcisi skorların her zaman aralıkta bir sayı olmasını istiyor; `null` "servis bozuk" sayılıyor |
| 5 | Aksi hâlde `livenessScore` ve `similarity`, kullanılabilir karelerin skorlarının ortalaması. Canlılık kalsa bile benzerlik hesaplanıp dönüyor | Olay kaydında iki skor da görünsün; D6 ve H1 ölçümünde iki skor ayrı ayrı lazım |
| 6 | `passed` = `livenessScore ≥ liveness_threshold` **ve** `similarity ≥ match_threshold` (sınır değer geçer) | — |
| 7 | İkisi de kalırsa `LIVENESS_FAILED`, yalnızca benzerlik kalırsa `IDENTITY_MISMATCH`; `passed=true` ise `reason` `null` | Sahte yüz önce gelir: sahte bir yüzün benzerliği anlamlı değil |
| 8 | `referenceVector` 512 değer olmalı; sonlu olmayan değer veya sıfır vektör 422 `VALIDATION_ERROR`; birim uzunlukta değilse servis yeniden normalize ediyor | Bu bizim isteğimizin hatası, adayın değil; kosinüs benzerliği yalnızca yöne bakıyor |

**Kayıt (enroll)** sırasıyla `INVALID_IMAGE`, `NO_FACE`, `MULTIPLE_FACES`, `FACE_TOO_SMALL`, `IMAGE_TOO_BLURRY` kontrol ediyor. `qualityScore` (0,5–1) karar için kullanılmıyor, yalnızca bilgi: yüz boyu / `min_face_px` ve netlik / `min_sharpness` oranlarının küçüğü, 2'de kesilip 2'ye bölünüyor.

**Eşikler ve nasıl belirlendi**

| Eşik | Değer | Nasıl belirlendi | Ne zaman yeniden bakılacak |
|---|---|---|---|
| `verify.match_threshold` | 0,164 | LFW'de (resmî `pairs.txt`, 6000 çift) bizim hattımızla (MediaPipe hizalama + `w600k_mbf`) FAR ≈ %1 eşiği: FAR %0,97, FRR %0,93, doğruluk %99,05 (`docs/threshold-D2.md`, `scripts/calibrate_threshold.py`). Literatürden alınan başlangıç değeri 0,32'ydi; bu hat için fazla katı çıktı | Gerçek kayıt fotoğrafı + kamera kareleriyle; yapılmadı, gelecek çalışma |
| `verify.liveness_threshold` | 0,5 | Silent-Face `test.py` kararının tek sayıya indirgenmiş karşılığı (aşağıda) | H1 (D6) bu eşikte ölçüldü, eşik değişmedi (`docs/deney1/sonuc-celeba-spoof.md`) |
| `enroll.min_face_px` | 84 | Yüz ağı kutusu ArcFace'in 112×112 hizalı kesitinde medyan 84 px (LFW, p5–p95 78–91); daha küçük yüz büyütülerek hizalanıyor | Kayıt reddi şikâyetine göre |
| `enroll.min_sharpness` | 20 | LFW'de net yüzlerin p5'i 28,9; σ = 1,5 px bulanıklığın medyanı 14,8, p95'i 26,8 | Kayıt reddi şikâyetine göre |

- **LFW eşiğinin anlamı ve sınırı.** LFW'nin farklı kişi çiftleri rastgele eşleştirilmiş yabancılar. %1 FAR, rastgele 100 yabancıdan birinin eşleşmesi demek; adaya benzeyen birinin yerine girmesini ölçmüyor. %1 yalnızca 29 çifte dayanıyor ve LFW web fotoğrafı. Bu yüzden 0,164 bir başlangıç değeri. Gerçek kayıt fotoğrafı ve kamera kareleriyle yeniden ölçülmedi (D6 yalnızca canlılığı ölçtü); **gelecek çalışma**. Değişirse yalnızca `config.yaml` değişir.
- **Canlılık eşiği ve `test.py`.** Skor, iki modelin softmax toplamında gerçek yüz sınıfının payı (toplam / 2). `test.py` bir görüntüyü toplam tahminin argmax'ı 1. sınıfsa "Real Face" sayıyor. Skor 0,5'in üstündeyse argmax kesin 1; 1/3'ün altındaysa kesin değil; 1/3–0,5 arasında sonuç diğer iki sınıfın (baskı ve ekran) dağılımına bağlı. Servis tek sayıyla karar verdiği için bu ara bölge "sahte" sayılıyor, yani 0,5 tutucu taraf. **H1'de ikisi de raporlanacak:** varsayılan eşikte (0,5) sonuç ve `test.py`'nin argmax kararı (`LivenessResult.probabilities` ile hesaplanıyor). İki sonuç arasındaki fark ara bölgedeki kare sayısını gösterecek.

**Boyut sınırları**

| Sınır | Değer | Gerekçe |
|---|---|---|
| Kayıt fotoğrafı | 5 MiB (base64 en fazla 6 990 508 karakter) | api'deki `ImageFile.MaxPhotoBytes` ile aynı; aşan istek `VALIDATION_ERROR` |
| Kare | 1 MiB (base64 en fazla 1 398 104 karakter), 3–5 kare | api'deki `ImageFile.MaxFrameBytes` ile aynı |
| Uzun kenar | 6000 px; aşan görüntü `INVALID_IMAGE` | Kenar, çözmeden önce dosya başlığından (JPEG SOF, PNG IHDR, WebP VP8/VP8L/VP8X) okunuyor: 5 MiB'lık sıkıştırılmış bir PNG çözülünce gigabaytlarca bellek isteyebilir. 4096, bazı telefonların varsayılan 24 MP fotoğraflarını (5712×4284) reddederdi; 6000 px'te en kötü durum ≈108 MB bellek |
| Biçim | JPEG, PNG, WebP; ilk baytlara bakılıyor; EXIF yönü uygulanıyor | api ile aynı kural (K-27); yan kaydedilmiş telefon fotoğrafında yüz bulunabilsin |

**Netlik ölçeklemesi.** Laplacian varyansı, yüz kesitinin kısa kenarı 112 px'e (ArcFace giriş kenarı) ölçeklendikten sonra hesaplanıyor (`face_landmarks.sharpness`). Ham değer çözünürlüğe çok bağlı: LFW'de aynı net yüz 4 kat büyütülünce medyan 191'den 3,8'e düşüyordu, yani yüksek çözünürlüklü telefon fotoğrafları "bulanık" sayılırdı. Ölçeklemeden sonra büyütülmüş net yüz (medyan 101,7) orijinaliyle (89,8) aynı aralıkta.

**Günlük.** Uç başına yalnızca uç, sonuç kodu (`OK`, `PASSED` ya da hata/neden kodu) ve süre; görüntü, vektör ve skor yazılmıyor (K-27, KVKK).

**Sözleşme testi.** `VisionContractTests`'in 4 testi bu kuralla gerçek vision'a karşı geçiyor. `AIGUARD_TEST_FACE` en fazla 1 MB olmalı: test, kayıt fotoğrafını doğrulamaya kare olarak da gönderiyor.

---

## K-30 · Sınav sırası kamera, ses, izin ve tarayıcı olayları (S4)

S4 kartı tarayıcının `frames`, `audio` ve `events` uçlarına göndermesini istiyor. `frames` ve `audio` API'de yoktu; Dilan'la (D4/D5) konuşulup S4'te eklendi. İzin geçişlerinin ucu da K-24 tablosu gereği S4'te.

**Uçlar** (`SessionMonitoringController`; yalnızca aday ve yalnızca kendi oturumu, başkasının oturumu 404, her istekte IP kontrolü):

| Uç | Gövde | Yanıt |
|---|---|---|
| `POST /api/sessions/{id}/frames` | multipart, alan `frame`; JPEG/PNG/WebP, en fazla 1 MiB | 202 boş; 400 biçim/boyut; 409 sınav sürmüyor; 429 hız sınırı |
| `POST /api/sessions/{id}/audio` | multipart, alan `audio`; WebM ya da WAV, en fazla 256 KiB | 202 boş; 400; 409; 429 |
| `POST /api/sessions/{id}/permission` | `{ "granted": false \| true }` | 200 `{ state }`; tekrar bildirim de 200; 409 sınav sürmüyor ya da süre doldu |

**Kararlar**

- **İzinsiz süreyi sunucu ölçüyor, tarayıcı göndermiyor.** Kart "izin geri gelince izinsiz süre (`durationSec`) ile olay kapatılır" diyor. Süreyi tarayıcı bildirseydi aday `durationSec: 0` gönderip boşluğu gizleyebilirdi. İzin kalkınca oturuma `PermissionRevokedAt` yazılıyor (yeni göç `S4_PermissionRevokedAt`). İzin gelince süre sunucu saatiyle hesaplanıp `PERMISSION_REVOKED` olarak `RecordSystemEventAsync` ile yazılıyor. `CONNECTION_LOST`'taki `DisconnectedAt` ile aynı yöntem (K-24).
- **Sınav izin beklerken biterse süre yine yazılıyor.** Teslimde ya da otomatik teslimde (`SessionTimekeeper`) izinsiz süre bitiş anına kadar, süre sonunu geçmeden yazılıyor ve `PermissionGap` işareti konuyor. Aday hiç dönmese de oturum incelemeye düşüyor (FR-17).
- **Tekrarlanan bildirim süreyi kısaltmıyor.** Kamera ve mikrofon ayrı ayrı "ended" verebilir; ikinci `granted: false` ilk anı değiştirmiyor.
- **Kare ve ses yalnızca `InProgress`'te kabul ediliyor.** İzin beklerken, bağlantı kesikken, sınav başlamadan ya da bittikten sonra 409.
- **Biçim dosyanın ilk baytlarından.** Content-Type'a güvenilmiyor: görüntüde K-27'deki `ImageFile` kuralı, seste WebM (EBML `1A 45 DF A3`) ya da WAV (`RIFF….WAVE`).
- **Sunucu tarafı hız sınırı.** Oturum ve tür başına 250 ms'den sık gelen parça 429 alıyor (`SessionMediaRateLimiter`), yani en fazla saniyede 4. İlk sürümde 500 ms'ydi; tarayıcı denemesinde ağ gecikmesi değişince saniyede bir gönderilen meşru kareler sunucuya 500 ms'den yakın vardı ve düştü. Sınır API belleğinde; API tek örnekle çalışıyor (S-17 ile aynı varsayım).
- **Kare bağlantıyı canlı tutuyor.** Kare ya da ses geldiğinde `LastSeenAt` en geç 5 sn'de bir yazılıyor. Her saniye veritabanına yazılmıyor; kesinti eşiği (30 sn) bunun çok üstünde.
- **Analiz D4/D5'te.** Uçlar veriyi `IMediaAnalyzer`'a veriyor. Şimdiki uygulama (`PendingMediaAnalyzer`) hiçbir şey yapmıyor, çünkü vision'ın analiz uçları henüz 503 dönüyor ve her saniye `MONITORING_GAP` üretirdi. D4/D5 bu arayüzü vision istemcisiyle uygulayıp kaydı değiştirecek. Olay kuralları (S-20) ve `MONITORING_GAP` orada. *D4'te yapıldı (K-45): kare analizi CameraMonitor'da; PendingMediaAnalyzer kaldırıldı. Ses D5'te yapıldı (K-52).*
- **Hiçbir şey saklanmıyor.** Kare ve ses istek bitince bellekten çıkıyor. Tarayıcıda da kuyruğa ya da depolamaya yazılmıyor (kart).

**Önyüz** (`web/src/exam/`):

- `useExamMonitoring`: `InProgress`'te `getUserMedia({ video, audio })`. İzin verilmezse, bir iz "ended" olursa ya da site izni "engelle"ye çekilirse (`navigator.permissions` değişikliği) `granted: false` bildirilip oturum yeniden okunuyor; hangisi önce gelirse bir kez. `PermissionPending`'de "Kamera ve mikrofona izin ver" düğmesi izni yeniden alıp `granted: true` gönderiyor. Sınav dışında kamera ve mikrofon kapatılıyor; bağlantı kesikken açık kalıyor.
- **Sorular yalnızca kamera ve mikrofon açıkken görünüyor.** İzin istemi yanıtlanana ya da izin verilene kadar sorular yerine açıklama gösteriliyor, süre işliyor. Bu önyüzde uygulanıyor; sunucu `InProgress`'te soruları yine döndürüyor (S-29).
- `mediaMonitor`: saniyede bir kare (en fazla 640 px genişlik, JPEG 0,8). Önceki kare gitmeden yenisi gönderilmiyor, yavaş bağlantıda istek birikmiyor. Ses `MediaRecorder` ile ~1 sn parçalar. **Kayıt her parçada yeniden başlatılıyor:** `timeslice` ile yalnızca ilk parçada WebM başlığı olur, vision ise her parçayı ayrı çözüyor.
- `browserEvents`: `visibilitychange` ve `blur`/`focus` → `TAB_BLUR`, süresiyle dönüşte. Aday hiç dönmese de ayrılma 60 sn'de bir o ana kadarki süresiyle bildiriliyor. `fullscreenchange` → `FULLSCREEN_EXIT`, `copy`/`cut`/`paste` → `COPY_PASTE`, `contextmenu` → `RIGHT_CLICK`. Aynı tür saniyede en fazla bir kez. Olaylar engellenmiyor, yalnızca bildiriliyor.
- **Tam ekran düğmesi.** Hiçbir ekran tam ekrana geçmediği için `FULLSCREEN_EXIT` hiç oluşmazdı. Sınav ekranına "Tam ekrana geç" düğmesi eklendi; tarayıcılar tam ekranı yalnızca kullanıcı tıklamasıyla açıyor.
- `PERMISSION_REVOKED` tarayıcıdan `events` ucuna gönderilmiyor; A2'deki katalog bunu hâlâ kabul ediyor (K-16), ama süreyi bu uç taşıdığı için kullanılmıyor.

---

## K-31 · İnceleme paneli, aday raporu ve bildirimler (A4)

Değerlendirici panelinin (S5) ve aday rapor sayfasının (E6) arka ucu (FR-27–FR-33). Kod: `Application/Review`, `Api/Controllers/ReviewController`, `ReportsController`, `EvidenceController`, `Api/Review/ReviewHub`.

**Uçlar**

| Uç | Kim | Ne yapar |
|---|---|---|
| `GET /api/review/exams/{examId}/sessions?risky=&flags=&sort=` | Değerlendirici, Admin | Oturum listesi ve karar bekleyen sayısı (`pendingCount`, FR-29). `flags` birden fazla verilebilir (`flags=NoAgent&flags=Indicated`), en az biri olanlar döner. `sort`: `Priority` (varsayılan), `Score`, `StartedAt` |
| `GET /api/review/sessions/{id}` | Değerlendirici, Admin | Olay zaman çizelgesi, olay katkıları, skor geçmişi, notlar, karar, kanıt karesi bağlantıları |
| `POST /api/review/sessions/{id}/decision` | Değerlendirici | `{ decision: Clean \| Suspicious \| Violation, note }` |
| `POST /api/review/sessions/{id}/notes` | Değerlendirici | `{ text }`; 201 ve eklenen not |
| `POST /api/events/{id}/false-alarm` | Değerlendirici | Olayı yanlış alarm işaretler |
| `GET /api/reports/exams/{examId}/sessions/{sessionId}` | Değerlendirici, Admin | Aday bazında rapor |
| `GET /api/evidence/{id}?exp=&sig=` | İmzalı bağlantıyı taşıyan | Kanıt karesi (aşağıda) |
| SignalR `/hubs/review` | Değerlendirici, Admin | `SessionReadyForReview` mesajı |

**Erişim.** Değerlendirici yalnızca `ExamAssignments`'ta `(ExamId, UserId, Role = Reviewer)` kaydı olan sınavı görür (K-23). Admin bütün sınavları okur ama karar, not ve yanlış alarm uçları ona kapalı (403): karar değerlendiricinin işi, Admin'in okuması E6'daki rapor sayfası ve denetim için. Atanmadığı sınavın oturumu için değerlendiriciye 404 dönüyor; oturumun varlığı da söylenmiyor (K-20'deki aday kuralıyla aynı).

**İnceleme durumu (`status`).** Listede ve detayda her oturumun bir inceleme durumu var. Süren ve iptal edilen oturumlar listede yok.

| Durum | Ne zaman | Karar verilebilir mi |
|---|---|---|
| `AwaitingReview` | `Completed` ve en az bir işaret var (`Risky`, `NoAgent`, `Indicated`, `PermissionGap`, `MonitoringGap`) | Evet |
| `Completed` | `Completed`, hiç işaret yok | Hayır (kart: "yalnızca riskli veya işaretli") |
| `Decided` | Karar verildi | Hayır, karar bir kez verilir |
| `NotStarted` | Rıza, eşleştirme veya doğrulama adımında kalıp son başlangıç zamanını kaçırdı (S-16) | Hayır; not yazılabilir |

**Sıralama.** Varsayılan sırada önce karar bekleyenler, sonra işaretliler (karar verilmiş olanlar dahil), sonra skor. Böylece yalnızca `NoAgent` işaretli, skoru 0 olan bir oturum da üstte kalıyor (FR-27). Satırdaki kısa gerekçe, kaydedildiği andaki katkısı en yüksek olayın gerekçesi (yanlış alarmlar hariç).

**Karar.** Oturum kilitlenip (K-18) `TransitionTo(Decided)` ile geçiyor; `ReviewerDecision` ve denetim kaydı (`review.decision`, kararın kendisi ve not olup olmadığı) aynı işlemde yazılıyor. Oturum başına tek karar indeksi eşzamanlı ikinci kararı da reddediyor (409). Not en fazla 4000 karakter.

**Notlar (S-1).** Ayrı `reviewer_notes` tablosu: bir oturuma birden fazla not, her biri yazanı ve zamanıyla. Karar verilmeden önce ve sonra yazılabiliyor, düzenlenmiyor ve silinmiyor. Karardaki not (`ReviewerDecision.Note`) kararın gerekçesi olarak ayrı kalıyor. Not metni denetim kaydına kopyalanmıyor, yalnızca hangi notun kimin tarafından eklendiği yazılıyor.

**Yanlış alarm.** Olay silinmiyor; `IsFalseAlarm`, işaretleyen ve zaman yazılıyor. Olay skora artık girmiyor (K-17): oturumun skoru bitiş anına göre yeniden hesaplanıp kaydediliyor, eski ve yeni skor denetim kaydında (`event.false_alarm`). `Risky` işareti kalıyor; değerlendirici oturumun neden incelemeye düştüğünü görmeye devam etmeli. Karar verilmiş oturumda yanlış alarm işaretlenemiyor (kararın dayandığı kanıt sonradan değişmesin). İşaret geri alınamıyor; yanlışlıkla işaretlenirse not yazılmalı.

**Detaydaki katkılar ve skor geçmişi.** Katkılar sınav bitiş anına göre risk motorundan yeniden hesaplanıyor (azalma, tekrar ve tür üst sınırı dahil); toplamları kayıtlı skorla aynı. `Event.ScoreContribution` ise olayın kaydedildiği andaki değer, ayrıca gösterilmiyor. Skor geçmişi (grafik verisi) olayların başlangıç ve bitiş anlarında ve düzenli aralıklarla (en az 1 dakika, en fazla ~300 nokta) hesaplanan skorlardan oluşuyor; azalma eğrisi de böylece görünüyor.

**Kanıt karesi bağlantısı.** Panel kareyi `<img src>` ile açıyor ve tarayıcı bu istekte `Authorization` başlığı göndermiyor. Bu yüzden yetki kontrolü bağlantıyı üreten detay ucunda yapılıyor ve bağlantı imzalı:

- `sig = HMAC-SHA256(anahtar, "evidence|{frameId}|{exp}")`, base64url. Bağlantı 5 dakika geçerli.
- İmza kare kimliğine ve son tarihe bağlı: başka bir kareye ya da daha uzun süreye çevrilemiyor. Ömründen uzun son tarih taşıyan bağlantı da reddediliyor.
- Geçersiz bağlantıda 404 dönüyor; karenin var olup olmadığı söylenmiyor. İmza geçersizse veritabanına ve dosyaya hiç dokunulmuyor. Yanıt `Cache-Control: private, no-store` ve `X-Content-Type-Options: nosniff`.
- Şifresi çözülemeyen dosya (bozulmuş ya da başka bir dosyayla değiştirilmiş, GCM etiketi tutmuyor) 500 yerine 404 dönüyor ve bütünlük sorunu olarak loga yazılıyor.
- Anahtar her açılışta rastgele üretilip yalnızca bellekte tutuluyor. API yeniden başlarsa eski bağlantılar geçersizleşiyor; panel detayı yeniden isteyip yeni bağlantı alıyor. Tek API örneğiyle çalıştığımız için yeterli (S-17); birden fazla örnek olursa anahtar ortak bir yerden okunmalı.
- `EvidenceController` bu yüzden `[AllowAnonymous]` (K-20'deki gerekçe kuralı).

**Bildirim (SignalR).** Oturum teslim edildiğinde ya da süresi dolup otomatik teslim edildiğinde (E4), işaretliyse `SessionReadyForReview` gidiyor: `{ sessionId, examId, riskScore, flags, endedAt }`. Aday adı gönderilmiyor; panel mesajı alınca listeyi yeniden çekiyor.

- Değerlendirici bağlanınca atandığı sınavların gruplarına ekleniyor. Mesaj yalnızca o sınavın grubuna ve Admin'lere gidiyor. Bağlıyken yapılan yeni atama bir sonraki bağlantıda geçerli oluyor.
- Mesaj teslim kaydedildikten (commit) sonra gidiyor. Gönderim hatası teslimi bozmuyor, yalnızca loga yazılıyor. API düşerse bildirim kaybolabiliyor ama oturum listede yine görünüyor; bildirim yalnızca kolaylık.
- Bağlantı belirtecin süresi dolunca (15 dk) kapanıyor (`CloseOnAuthenticationExpiration`); istemci yeni belirteçle yeniden bağlanıyor. Böylece pasife alınan ya da rolü değişen kullanıcı açık bağlantıyla bildirim almaya devam edemiyor (E2, FR-02).
- Tarayıcı WebSocket'te başlık gönderemediği için belirteç `access_token` sorgu parametresiyle geliyor. Bu yalnızca `/hubs` altında kabul ediliyor, REST uçlarında belirteç URL'de taşınmıyor. nginx'te `/hubs/` için ayrı `location` var: erişim günlüğü kapalı (belirteç loga düşmesin) ve okuma zaman aşımı 1 saat. Vite geliştirme sunucusunda da `/hubs` yönlendiriliyor.
- Önyüz (S5): `new HubConnectionBuilder().withUrl('/hubs/review', { accessTokenFactory: () => token }).withAutomaticReconnect().build()` ve `connection.on('SessionReadyForReview', …)`.
- `SessionService` ve `SessionTimekeeper` bildirimciyi kurucuda isteğe bağlı alıyor. Testler oturum akışını bildirimsiz kurabiliyor; uygulamada DI her zaman veriyor.

**Diğer korumalar.** Karar ve not uçlarında gövde 32 KB ile sınırlı (`RequestSizeLimit`; TestServer bu sınırı uygulamadığı için testte özniteliğin varlığı kontrol ediliyor). Liste, detay ve rapor yanıtları kişisel veri içerdiği için `Cache-Control: no-store`.

**Aday raporu.** Sınav sonucu (her soruda en yüksek `seq`'li cevap geçerli; doğru, yanlış, boş ve bağlantı kesikken verilen cevap sayısı), risk skoru ve işaretler, olay türü başına sayı, yanlış alarm sayısı ve katkı, en çok katkı yapan üç gerekçe, doğrulama denemesi sayısı, karar ve notlar. Hiç başlamayan oturumda sonuç `null` ("0 doğru" yanıltıcı olurdu). Zaman çizelgesi ve kanıt kareleri raporda yok, detay ucunda.

**Sınırlılıklar ve sonraki kartlara notlar**

- Kanıt karesinin açılması denetim kaydına yazılmıyor; erişim matrisi ve kayıt kuralları A5'te ele alınabilir. *A5'te: detay ve rapor açılışı `review.view` / `report.view` olarak yazılıyor, matris policy'lerle uygulanıyor (K-32).*
- `EvidenceFrame.DeleteAfter` geçmiş ama henüz silinmemiş bir kare detayda bağlantıyla görünüyor; silme A5'teki zamanlanmış görevde. Dosya silinmişse uç 404 dönüyor. *A5'te: görev günde bir çalışıyor (K-32).*
- Değerlendirici değiştirilirse (atama kaldırılırsa) eski değerlendiricinin kararı ve notları kalıyor; yeni değerlendirici görüyor ama aynı oturuma ikinci karar veremiyor.

---

## K-32 · Veri koruma: saklama süreleri, değiştirilemez kayıtlar, erişim matrisi, rıza metinleri (A5)

KVKK ve GAB 3.3.8'deki veri yaşam döngüsünün koda dökülmesi (FR-34, FR-35, FR-36). Kod: `Application/DataProtection`, `Application/ConsentTexts`, `Application/Audit`, `Api/Auth/AccessPolicies`, `Api/DataProtection/DataRetentionWorker`.

**Saklama süresi görevi.** `DataRetentionService` günde bir çalışıyor (`DataRetentionWorker`; ilk tur açılıştan 1 dakika sonra, `Retention:IntervalHours` ile değiştirilebilir, `Retention:Enabled=false` ile kapanıyor). Silinenler:

| Veri | Ne zaman | Not |
|---|---|---|
| Kanıt karesi (dosya + kayıt) | `DeleteAfter` geçince (sınavın saklama süresi, varsayılan 30 gün) | Önce dosya, sonra kayıt: kayıt kalırsa sonraki tur siler, tersi olsa şifreli dosya sahipsiz kalırdı |
| Olaylar, kareleri, ajan sinyalleri, doğrulama denemeleri | Sınavın saklama süresi sonunda | Oturum satırı, skor, cevaplar, notlar ve karar **kalıyor**; sınav sonucu ve karar silinmiyor. Oturumda `MonitoringDataDeletedAt` doluyor |
| Referans yüz vektörü | Adayın son sınavından 30 gün sonra | "Son sınav": adayın oturumlarındaki en son bitiş, son istek ya da açılış. Hiç sınava girmemişse kayıt anından. Aday sonra yeniden fotoğraf yüklemeli |
| Rıza kayıtları | 1 yıl sonra (geri alınmışsa geri alma anından) | Hâlâ duran bir yüz vektörünün dayandığı rıza silinmiyor |
| Denetim kayıtları | 1 yıl sonra | Veritabanı tetikleyicisinin izin verdiği tek silme (aşağıda) |

Saklama süresinin başladığı an: biten oturumda bitiş anı, hiç başlamayan oturumda sınav penceresinin kapanışı (o andan sonra oturum başlayamıyor). Süren oturumlara dokunulmuyor. Her oturum kendi işleminde ve satır kilidiyle (K-18) temizleniyor; aynı anda yanlış alarm işaretleyen istekle yarışmıyor.

Her silme denetim kaydına yazılıyor: `retention.session_purged` (oturum başına, kaç olay/kare/sinyal/doğrulama gittiği), `retention.face_template_deleted` (aday başına) ve turun özeti `retention.cleanup`. Bu kayıtlarda kişisel veri yok, yalnızca kimlik ve sayı.

**Saklama süresinden sonra inceleme ekranı.** Detay ve rapor yanıtlarında `monitoringDataDeletedAt` var. Doluysa olay listesi, skor grafiği ve gerekçeler boş; skor, işaretler, sınav sonucu ve karar kayıtlı hâliyle görünüyor. Grafik bilerek boş: olaylar olmadan yeniden hesaplansa sıfırdan oluşan, kayıtlı skorla çelişen bir eğri çıkardı.

**Değiştirilemez denetim kaydı (K-10'un ikinci adımı).** Uygulama veritabanına tabloların sahibi olan kullanıcıyla bağlandığı için `REVOKE` tek başına işe yaramıyor (sahip yetkiyi geri verebilir). Bu yüzden göçle iki tetikleyici eklendi:

- `audit_logs`: `UPDATE` ve `TRUNCATE` hiç, `DELETE` yalnızca 1 yıldan eski kayıtta kabul. Kod tarafında silmenin tek yolu `IAppDbContext.DeleteAuditLogsOlderThanAsync`; saklama görevi dışında çağrılmıyor.
- `consent_texts`: `UPDATE`, `DELETE`, `TRUNCATE` hiç kabul edilmiyor.

`ExecuteUpdate`, `ExecuteDelete` ve ham SQL interceptor'a uğramıyor; bunları artık tetikleyici durduruyor. Interceptor da genelleşti: `IAppendOnly` işaretli her varlık (`AuditLog`, `ConsentText`) için çalışıyor (`AppendOnlyInterceptor`). Ayrı ve yetkisi kısıtlı bir veritabanı kullanıcısı (S-7) hâlâ önerilir ama Docker ve CI kurulumunu değiştirdiği için bu karta alınmadı.

**Erişim matrisi.** GAB 3.3.8'deki matrisin her satırı bir policy (`AccessPolicies`). Uçlar artık rol adı değil policy adı kullanıyor:

| Policy | Matris satırı | Rol |
|---|---|---|
| `TakeExam` | Atandığı sınavı çözme, kendi rızasını verme ve geri alma | Aday |
| `ReviewRead` | Kanıt karelerini ve olayları inceleme, rapor, bildirim hub'ı | Gözetmen, Yönetici |
| `ReviewDecide` | Yanlış alarm, not ve karar | Gözetmen |
| `Manage` | Kullanıcı, sınav, soru, atama, saklama süresi | Yönetici |
| `ReadAuditLog` | Denetim kaydını görüntüleme | Yönetici |

Policy yalnızca rolü kontrol ediyor; "kendi oturumu" ve "atandığı sınav" kuralı servislerde kalıyor (K-20, K-23, K-31). `AccessMatrixTests` uygulamadaki her ucu yansımayla bulup beklenen tabloyla karşılaştırıyor: **yeni bir uç ekleyen ya da yetkisini değiştiren, bu testteki tabloyu da güncellemeli.** Aynı test, `Roles = ...` kullanan bir uç kalmadığını ve hiçbir yanıt tipinde yüz vektörü, şablon ya da sayı dizisi alanı olmadığını da kontrol ediyor ("referans yüz vektörünü görme: kimse").

**Denetim kaydı ucu.** `GET /api/audit-logs?action=&actorUserId=&targetType=&targetId=&from=&to=&page=&pageSize=` (yalnızca Admin, `ReadAuditLog`). En yeni önde, sayfa en fazla 200. `action` işlem adının başıyla eşleşiyor (`review.`, `retention.`). Yazma ucu yok.

**Kişisel veri ekranlarının kaydı.** İnceleme detayı (`review.view`, verilen kanıt bağlantısı sayısıyla) ve rapor (`report.view`) her açılışta, bakan kişinin adına denetim kaydına yazılıyor. Kanıt karesinin kendisi girişsiz imzalı bağlantıyla açıldığı için (K-31) kayıt, bağlantının verildiği anda tutuluyor. Erişimi olmayanın isteği veri göstermediği için kaydedilmiyor.

**Rıza metinleri.** `consent_texts` tablosu: tür (`Biometric`, `Session`), sürüm, başlık, metin, yayım anı. İlk sürümler (`kvkk-biometric-v1`, `kvkk-session-v1`) göçle geliyor; metinler GAB 3.3.8'deki yaşam döngüsü tablosuna göre yazıldı (`ConsentTextBodies`). Yayımlanan metin değişmiyor; metin değişecekse aynı türde yeni sürüm yeni bir göçle ekleniyor. Güncel sürüm, türün en son yayımlanan kaydı. Rıza kaydeden uçlar (A3) artık sürümü ayarlardan değil bu tablodan kontrol ediyor; eski sürümle gelen rıza A3'teki gibi reddediliyor (`BiometricOptions`'taki iki sürüm ayarı kaldırıldı).

- `GET /api/consent-texts/{type}`: güncel metin. Önyüz rıza ekranında bunu gösterip `version`'ı rıza isteğiyle geri göndermeli.
- `GET /api/consent-texts/{type}/{version}`: adayın geçmişte kabul ettiği metin.

Metinler herkese aynı ve kişisel veri içermediği için giriş yapmış her kullanıcı okuyabiliyor. Gerçek kullanımda metinlerin kurumun hukuk birimince gözden geçirilmesi gerekiyor (GAB 3.3.8).

**Raporun dışa aktarılması (FR-34).** Kartın görev satırı FR-34'ü anıyor ama kontrol listesinde yoktu; ekip kararıyla A5'e eklendi. Aynı rapor ucu `?format=Xlsx` ya da `?format=Pdf` ile dosya olarak iniyor (boşsa JSON). Erişim JSON raporla aynı (`ReviewRead`, atandığı sınav). İçerik JSON raporla aynı: özet, sonuç, işaretler, öne çıkan gerekçeler, olay türü özeti, karar ve notlar; zamanlar Türkiye saatiyle. Her dosyada "sistem kopya kararı vermez, karar desteğidir" uyarısı var (GAB 3.3.8).

- Dosya adı `aday-raporu-{oturum}.xlsx|pdf`; aday adı dosya adına girmiyor.
- Not ve ad gibi kullanıcı metinleri Excel'e düz metin olarak yazılıyor; `=` ile başlayan bir not formül olarak çalışmıyor (formül enjeksiyonu).
- İndirme denetim kaydına `report.export` (biçimiyle) olarak yazılıyor: kişisel veri sistemin dışına çıkıyor.
- Kod: `Application/Abstractions/IReportExporter`, `Infrastructure/Reports` (`ExcelReportExporter`, `PdfReportExporter`, ortak Türkçe etiketler `ReportText`).

| Paket | Sürüm | Lisans | Not |
|---|---|---|---|
| ClosedXML | 0.104.2 | MIT | Excel |
| QuestPDF | 2025.7.4 | QuestPDF Community | Akademik ve küçük ölçekli kullanımda ücretsiz; lisans türü kodda bildiriliyor (`LicenseType.Community`). Yıllık geliri 1 milyon doları aşan bir kurumda ücretli lisans gerekir |

PDF'in yazı tipi kütüphanenin gömülü Lato'su (Türkçe karakterleri içeriyor); Docker imajına (`aspnet:8.0`, Debian) ek paket gerekmiyor. Docker'da PDF üretimi E5b'de elle denenmeli.

**Kanıt karelerinin şifrelenmesi** A3'te yapılmıştı (K-26, AES-256-GCM, dosya adına bağlı bağlam); A5'te yalnızca silme eklendi.

**Sınırlılıklar**

- GAB'daki "itiraz süreci bitmişse" koşulu uygulanmadı: itiraz (FR-32) henüz yok, saklama süresi itirazı beklemiyor (S-26).
- "Silinen veriler 7 gün içinde yedeklerden de çıkar" kuralı kodda değil, yedekleme düzeninde (S-25).
- Reddedilen isteklerin (401/403) denetim kaydına yazılması (GAB 3.3.2) A5'te yapılmamıştı; sonradan eklendi (S-27, K-50).

---

## K-33 · Şifre sıfırlama (UI1)

Kartlarda ve GAB'da yok. Stitch'teki "Şifremi unuttum ve sıfırlama akışı" ekranı için eklendi; ekip kararıyla ayrı PR'da.

| Uç | Yetki | Gövde → Yanıt |
|---|---|---|
| `POST /api/auth/forgot-password` | açık | `{email}` → her durumda `202` |
| `POST /api/auth/reset-password` | açık | `{token, password}` → `204` · 400 |

| Kural | Değer | Gerekçe |
|---|---|---|
| Belirteç | 256 bit rastgele, 30 dk, tek kullanımlık; `users.password_reset_token_hash`'te SHA-256 özeti (K-08) | Davetle aynı yöntem; e-postadaki bağlantı bir kimlik bilgisi olduğu için ömür kısa |
| Yanıt | Hesap yok, pasif ya da daveti kabul edilmemiş olsa da `202` | E-postanın kayıtlı olup olmadığı sızmasın (K-20'deki giriş kuralıyla aynı) |
| Daveti kabul edilmemiş hesap | Sıfırlama gönderilmiyor | Bu kullanıcı davet bağlantısını kullanmalı; iki ayrı kanıt yolu açılmasın |
| Bekleme | Aynı hesaba 2 dk'da en fazla bir e-posta; yeni bağlantı eskisini geçersiz kılıyor | Başkasının adresine e-posta yağdırılamasın |
| Sıfırlama sonrası | Şifre kuralı (K-20), hesap kilidi kalkıyor, bütün yenileme belirteçleri iptal | Kilitlenen gerçek kullanıcı şifresini sıfırlayınca hemen girebilsin; çalınmış oturum kapansın |
| Denetim kaydı | `user.password_reset_request`, `user.password_reset` | FR-35 |

- Kurala uymayan şifre bağlantıyı harcamıyor; kullanıcı aynı bağlantıyla tekrar deneyebiliyor.
- Bağlantı `Web:BaseUrl` + `/reset-password?token=`. Davette olduğu gibi sahte gönderici loga yazıyor (S-15).
- Sınırlılık: hesap varken e-posta gönderildiği için yanıt süresi biraz uzayabiliyor. Sahte gönderici beklemediği için şu an fark yok; gerçek SMTP gelirse gönderim kuyruğa alınmalı.

---

## K-34 · Değerlendirici paneli önyüzü (S5)

K-31'deki uçların ekranı (FR-27–FR-33). Kod: `web/src/pages/Review*Page.tsx`, `web/src/api/review.ts`, `web/src/review/`.

| Adres | Ne gösterir |
|---|---|
| `/review` | Atandığı sınavlar (`GET /api/exams`, değerlendiriciye yalnızca atandıkları döner) |
| `/review/exams/:examId` | Oturum listesi: karar bekleyen sayısı, işaret rozetleri, risk/işaret süzgeci, sıralama, kısa gerekçe |
| `/review/sessions/:sessionId` | Solda risk grafiği ve olay zaman çizelgesi; sağda kanıt kareleri, karar, notlar |

- **Roller.** Sayfalar yalnızca `Reviewer`'a açık. Karar, not ve yanlış alarm düğmeleri zaten yalnızca değerlendiriciye çıkıyor (K-31); Admin okuma ekranı E6'daki rapor sayfası.
- **Karar düğmeleri** yalnızca `status = AwaitingReview` oturumda görünür. Karar ve yanlış alarm geri alınamadığı için önce onay penceresi açılıyor.
- **Bildirim.** Liste sayfası açıkken `/hubs/review`'e bağlanır; kendi sınavının `SessionReadyForReview` mesajında toast gösterir ve listeyi yeniden çeker. Bağlanamazsa liste yine çalışır (bildirim yalnızca kolaylık). Belirteç süresi dolmak üzereyse bağlanmadan önce yenilenir (`accessTokenFactory`).
- **Kanıt bağlantıları 5 dakika geçerli.** Kare açılmazsa (süre dolmuş) detay yeniden çekilir; bu en sık 30 saniyede bir yapılır.
- **Saklama süresi dolmuş oturum** (`monitoringDataDeletedAt`): grafik yerine açıklama gösterilir (K-32).
- Yeni bağımlılıklar (kartta adı geçiyor): `@microsoft/signalr` (MIT), `recharts` (MIT).

---

## K-35 · Önyüz tasarım sistemi (UI1)

Stitch tasarımı ve `DESIGN.md` (Sıcak Minimalizm: fildişi zemin, bordo ana eylem, lacivert menü) web'e taşındı. Ekranlar üç PR'da geliyor: 1–6 (tema, kabuk, giriş, profil, hata sayfaları), 7–13 (aday sınav öncesi akışı, K-37), 14–15 (sınav ve kesinti, K-38).

| Kural | Gerekçe |
|---|---|
| Renk, yazı, boşluk, gölge ve hareket değişkenleri yalnızca `web/src/styles/theme.css`'te; bileşenler anlamsal adları (`--color-primary`, `--color-text-muted`…) kullanır, renk kodu yazmaz | Renk değişince tek dosya değişsin |
| Her bileşenin stili yanındaki `.css` dosyasında (`components/Button.css`), sayfa düzenleri `layouts/` altında | Modüler; kullanılmayan sayfanın stili inmez |
| İkincil metin `#4B5B72` (DESIGN.md'deki `#798DA6` yalnızca çizgide); kehribar uyarı metni koyulaştırıldı | `#798DA6` fildişi zeminde 3:1, okunur metin için 4,5:1 gerekiyor (WCAG AA) |
| Manrope + Inter `@fontsource-variable` paketinden, CDN yok; Vite yazı tipini `data:` olarak gömmüyor | CSP `font-src 'self'`; kullanıcının IP'si üçüncü tarafa gitmiyor |
| Göz, kamera, kilit ikonu yok; şifre "Göster/Gizle" metniyle | DESIGN.md gözetim çağrıştıran metaforları yasaklıyor |
| Ekranda gerçek olmayan iddia yok (Stitch'teki "ISO 27001 sertifikalı", "256-bit SSL", sahte grafikler çıkarıldı); şifre kuralı ekranda sunucunun kuralı (8–128 karakter) | Kullanıcıyı yanıltmamak |
| Giriş dışındaki sayfalar `React.lazy` ile ayrı parça; kabuğun içinde ayrı `Suspense` | Adayın giriş sayfası sınav/kamera kodunu indirmiyor; sayfa değişince yan menü yerinde kalıyor |
| Giriş ekranlarında form dikeyde ortalanmıyor, sabit üst boşluktan başlıyor | Ekranlar arası geçişte başlık kaymıyor (ölçülen CLS 0) |
| Rolün açamayacağı sayfada 403 ekranı (eskiden sessizce ana sayfaya atılıyordu) | Kullanıcı nedenini görsün (Stitch ekran 6) |
| Yenileme belirteci reddedilince "Oturum süresi doldu" ekranı; kullanıcının kendi çıkışında gösterilmiyor (`tokenStore.endReason`) | Kullanıcı neden çıkarıldığını bilsin; giriş sonrası kaldığı sayfaya dönsün |
| Profilde şifre değişince aynı sekmede yeni şifreyle sessizce yeniden giriş | Sunucu bütün yenileme belirteçlerini iptal ediyor (K-20); aksi hâlde sekme 15 dk sonra düşerdi |
| "Beni hatırla (30 gün)" eklenmedi | Belirteçler bilerek yalnızca bellekte; 30 günlük açık oturum sınav güvenliğiyle çelişiyor |

**nginx güvenlik başlıkları** (`web/docker/nginx.conf`): `Content-Security-Policy` (yalnızca kendi kaynakları; `connect-src`'de ajanın yerel ucu `http://127.0.0.1:47321`, K-19), `Referrer-Policy: no-referrer` (davet ve sıfırlama bağlantısındaki belirteç başka siteye gitmesin), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Permissions-Policy` (kamera ve mikrofon yalnızca bu site), `Cross-Origin-Opener-Policy`. `/assets/` bir yıl önbellekte, `index.html` önbelleğe alınmıyor. Derlenmiş uygulama bu CSP ile denendi; ihlal yok.

**Testlerde:** `renderApp` artık `async`; sayfa parçalarını önceden yükleyip `act` içinde çiziyor. Testte `await renderApp(...)` yazın. Windows'ta testleri `C:\` (büyük harf) yolundan çalıştırın; `c:\` ile vitest modülleri iki kez yükleyip "failed to find the current suite" hatası veriyor.

---

## K-36 · Aday listesi ve kayıt fotoğrafı durumu (UI1)

Stitch "Sınavlarım" (ekran 7) ve "Kayıt fotoğrafı ve biyometrik rıza" (ekran 8) için. Kartlarda yok; ekip kararıyla ayrı API PR'ında.

| Uç | Yetki | Yanıt |
|---|---|---|
| `GET /api/exams`, `GET /api/exams/{id}` | değişmedi | Mevcut alanlara ek: `mySession: { id, state, startedAt, endedAt } \| null` |
| `GET /api/me/biometric` | `TakeExam` (aday) | `{ enrolled, enrolledAt, consentTextVersion }`; `Cache-Control: no-store` |

- `mySession` yalnızca adaya dolu, değerlendirici ve yöneticide `null`; başka adayın oturumu dönmüyor.
- En son oluşturulan oturum dönüyor, iptal edilmiş olsa da. Rızayı reddeden aday yeni oturum açabildiğini görsün (FR-10).
- Liste tek ek sorguyla dolduruluyor (N+1 yok).
- Biyometrik durum ucu vektörü ve fotoğrafı döndürmüyor. Rıza geri alınınca şablon silindiği için `enrolled: false` oluyor (K-27).

---

## K-37 · Aday akışı ekranları (UI1, Stitch 7–13)

| Karar | Gerekçe |
|---|---|
| Sihirbaz adımları: Aydınlatma ve rıza → Güvenlik ajanı → **Hazırlık** → Kimlik doğrulama. Stitch'te "Başla" en sondaydı | Sunucuda süre ve hak kimlik doğrulaması başarılı olunca başlıyor (K-24). Kurallar doğrulamadan sonra gösterilseydi aday onları okurken süresi işlerdi |
| Rıza metni ve sürümü `GET /api/consent-texts/{type}`'tan; rıza isteği bu sürümle gidiyor. Metin düz yazı olarak çiziliyor (HTML yorumlanmıyor) | Önyüz `kvkk-*-v1` sürümünü koda gömmüştü; A5'ten sonra metin değişirse her rıza 400 alırdı. Metni HTML olarak çizmek XSS'e kapı açardı |
| Kayıt fotoğrafı formu `consent` ve `consentTextVersion` alanlarıyla gidiyor | Önyüz `biometricConsent` ve `textVersion` gönderiyordu; sunucu (`PhotoUploadForm`) bunları okumadığı için her yükleme "açık rıza gerekli" ile reddediliyordu |
| `ApiError.title` Türkçe ProblemDetails başlığını veriyor; mesaj önce `detail`, yoksa Türkçe `title` | Fotoğraf, rıza ve doğrulama uçları nedeni `title`'da veriyor; önyüz bunu gösteremiyor, genel hata yazıyordu. İngilizce varsayılan başlıklar gösterilmiyor |
| Sınav kartının durumu saf fonksiyonda (`features/exams/examStatus.ts`), kart yalnızca çiziyor | Kurallar (pencere, son başlangıç, hak, fotoğraf, iptal) tek yerde ve ayrı test ediliyor |
| Tamamlanan sınavda yalnızca "Teslim edildi" görünüyor; karar ve risk adaya gösterilmiyor | Kararı değerlendirici veriyor; adaya bildirim ayrı bir iş (itiraz FR-32 yok) |
| Rıza reddi onay penceresiyle; reddedilince "hakkınız kullanılmadı" bilgisi | FR-10; yanlışlıkla tıklamada oturum iptal olmasın |
| Kamera kutusu açılmadan da 4:3 yer kaplıyor; yükleme yer tutucuları gerçek içerikle aynı yükseklikte | Sayfa kayması (ölçülen CLS 0) |
| Ajan durumu sekme arka plandayken yoklanmıyor | Gereksiz istek ve pil tüketimi olmasın |

Ortak parçalar: `hooks/useResource` (yükleme, iptal, yeniden deneme; geç gelen yanıt yenisinin üstüne yazmaz), `components/{Skeleton,EmptyState,Checkbox,Stepper}`, `features/camera/CameraView`, `features/consent/ConsentTextPanel`.

---

## K-38 · Sınav ekranı ve kesinti durumları (UI1, Stitch 14–15)

| Karar | Gerekçe |
|---|---|
| Sınav ekranı uygulama kabuğunun dışında (`/exams/:sessionId`), yan menü yok | Aday yalnızca sınava odaklansın; yanlışlıkla başka sayfaya gidilmesin |
| Oturum mantığı `features/exam/useExamSession.ts`'te (yenileme, IndexedDB kuyruğu, sıralı gönderim, kesintiden dönüş, teslim); ekran bileşenleri (`ExamTimer`, `QuestionCard`, `QuestionNavigator`, `ExamInterruptions`, `SubmitDialog`) yalnızca çizer | S3/S4'teki davranış aynen korundu; görünüm değişince mantık etkilenmesin |
| "Seçimi temizle" `selectedOption: null` gönderiyor | Sunucu boş cevabı destekliyor (K-24); aday yanlış seçimi geri alabilsin |
| "Daha sonra dön" işareti yalnızca istemcide, sunucuya gitmiyor | Sınav sonucuna etkisi yok; sunucu modeline alan eklemeye değmez. Sayfa yenilenince işaretler kaybolur |
| Çevrimdışıyken aday cevaplamaya devam ediyor; üstte bant ve bekleyen cevap sayısı görünüyor | Stitch 15. Cevaplar IndexedDB'de bekliyor, bağlantı gelince sırayla gidiyor (S3) |
| Teslim penceresi cevaplanan, boş ve işaretli soru sayısını söylüyor; bekleyen cevap varsa uyarıyor | Teslim geri alınamıyor; kuyruk gönderilemezse teslim tamamlanmıyor |
| Süre son 5 dakikada kehribar, son dakikada kırmızı; süre dolunca sorular kapanıyor, "otomatik teslim ediliyor" yazıyor | Sunucu teslimi kendisi yapıyor (K-24 `SessionTimekeeper`) |
| Teslimden sonra yalnızca "teslim edildi" ve cevaplanan sayısı; sonuç ve karar gösterilmiyor | Kararı değerlendirici veriyor |
| Üst çubuğun yüksekliği sabit; teslim düğmesi durum belli olana kadar görünmez ama yer kaplıyor | Ölçülen CLS: masaüstü 0,005, telefon 0,0004 |

---

## K-39 · Modern kurumsal İK tasarım yönü (UI1)

İlk denenen "resmî sınav evrakı" yönü (Fraunces, daktilo yazısı, kâğıt dokusu, mühür) ekipte eski nesil bulundu; yerine kullanıcının verdiği referansla (hiringcycle.ai) modern, kurumsal bir İK platformu yönü geçti. Ürün bilgisi ve tasarım ilkeleri `PRODUCT.md`'de.

| Kural | Gerekçe |
|---|---|
| Yazı Plus Jakarta Sans (başlık 750–800, gövde), `@fontsource` paketinden; IBM Plex Mono yalnızca kod/kimlik için (`.mono`). Inter, Manrope, Fraunces kaldırıldı | Referanstaki geometrik ve dostane karakter; Türkçe karakter desteği; CSP `font-src 'self'` |
| Renk: lacivert yan menü ve tanıtım panelleri (`--gradient-navy`), açık gök mavisi zemin, indigo `#4361EE` ana eylem; marka geçişi (gök mavisi → lila → gül) yalnızca giriş başlığında ve logoda | Kurumsal İK havası; geçişli yazı tek bir marka anında |
| Kartlar beyaz, 18px köşe, yumuşak lacivert gölge; düğmeler hap biçimli; rozetler yumuşak renkli hap | Modern ve okunaklı |
| Başlık üstüne küçük etiket konmaz; kartın kenarına renkli şerit konmaz | impeccable craft floor yasakları; vurgu tam çerçeve ya da zemin rengiyle |
| Yön bulma: her sayfada yol çubuğu (`PageHeader.breadcrumbs`), başlığın yanında "i" bilgi düğmesi (`InfoTip`), başlığın altında tek cümle açıklama. Uzun açıklama sayfada değil, bilgi kutusunda | Kullanıcı nerede olduğunu ve ne yapacağını bilsin; sayfa metinle dolmasın |
| İlk girişte rol bazlı 4 adımlık tanıtım (`OnboardingDialog`, `layouts/onboardingSteps.ts`), yan menüde "Tanıtımı yeniden göster". Görülme bilgisi tarayıcıda (`localStorage`); testlerde açılmaz | Kullanıcı isteği; metinler platformun gerçek davranışını anlatır. Lottie animasyonları sonra sol görsel alana gelecek |
| Hareket: `motion` kütüphanesi; sayfa geçişi, tanıtım adımları, bilgi kutusu. `MotionConfig reducedMotion="user"` ile hareket azaltma tercihine uyuluyor | Tek tek dağınık efekt yerine birkaç anlamlı an |
| Karar rozeti (`Seal`): yumuşak renkli daire, ikon ve yazı; eğim ve kenar yazısı yok. `ring`/`tilt` alanları geriye uyumluluk için duruyor | Eski mühür görünümü kaldırıldı, bileşen adı aynı |
| Belge numarası uydurma sayaç değil: `docNumber(id)` = `AG-<yıl>-<kimliğin ilk 4 karakteri>` | Ekranda gerçek olmayan bilgi yok (K-35) |
| Risk düzeyi sunucunun `Risky` işaretinden ("Eşik üstü/altı"); önyüz eşik tahmin etmiyor | Eşik `riskconfig.json`'da, tek kaynak sunucu |
| Verisi olmayan öğe eklenmedi: inceleme listesinde satır başına sinyal şeridi ve "% yanlış alarm" (liste uçları dönmüyor), J/K kısayolları (kartta yok), risk eğrisinde eşik çizgisi (eşik API'den dönmüyor), karar seçeneklerinin tanım metinleri (kartta/GAB'da yok). Kanıt görüntülemesi tek tek denetime yazılmadığı için ekranda "dosyayı açmanız denetim kaydına yazıldı" (`review.view`) deniyor | Ekranda gerçek olmayan iddia yok; kapsam dışı özellik yok |

---

## K-40 · Ekip PR'larındaki dosyalarda yapılan değişiklikler (UI1, `feature/UI1-teslim-ve-degerlendirici`)

Bu dal Yağmur'un son dalı `feature/UI1-sinav-ekrani`'nin (#33, altında #30, #31, #32) üstüne kurulu ve `dev`'i (Şeyma'nın #26'sı dahil) içine alıyor. Açık PR'lara (#30–#33) hiçbir commit atılmadı; aşağıdakiler yalnızca bu dalda. #30 ve #31 önce birleşirse bu dalın farkında yalnızca aşağıdaki değişiklikler ve yeni ekranlar kalır; #32 ve #33'ün içeriği bu dalda olduğu için o iki PR kapatılabilir.

### Birleştirme (`dev` → bu dal)

| Kimin | Dosya | Ne değişti | Neden |
|---|---|---|---|
| Şeyma (#26, S4) | `web/src/pages/ExamPage.tsx` → Yağmur'un `web/src/features/exam/ExamPage.tsx` | Eski sayfadaki `monitoring.ready` kontrolü yeni sınav ekranına taşındı: kamera ve mikrofon açılmadan sorular çizilmiyor, yerine "Sorular kamera ve mikrofon açılınca görünür…" bilgisi | #33 eski sayfayı siliyordu; birleşince bu S4 kuralı sessizce kaybolurdu (aday izin vermeden soruları görürdü) |
| Şeyma (#26, S4) | `web/src/features/exam/examPage.test.tsx` | Şeyma'nın 3 yeni testi yeni ekrana uyarlandı: `renderExam` artık `await` ile (K-35), kalan süre `timer` rolünden okunuyor. Test silinmedi, beklenen davranış değişmedi | Yağmur `renderApp`'i `async` yaptı ve süreyi ayrı bileşene aldı |
| Şeyma (S2 düzeltmesi) | `web/src/api/profile.ts` | Çakışmada Yağmur'un sürümü alındı | Aynı alan adı düzeltmesini (`consent`, `consentTextVersion`) Yağmur #32'de zaten yapmıştı; ayrıca rıza sürümünü sunucudan alıyor |
| Şeyma (S2 düzeltmesi) | `web/src/pages/profilePhoto.test.tsx` | Silindi | Yağmur #32'de sayfayı `features/biometric/ReferencePhotoPage`'e taşıdı; aynı kontroller (alan adları dahil) `referencePhoto.test.tsx`'te |

### Tasarım yönü (K-39)

| Kimin | Dosya | Ne değişti | Eski kullanım bozuldu mu? |
|---|---|---|---|
| Yağmur (#30) | `styles/theme.css` | Değerler: Manrope → Fraunces, kart beyaz, gölge yok, köşe 8px. Yeni adlar eklendi (`--font-mono`, `--color-seal`, `--texture-paper`…); eski adların hepsi duruyor | Hayır; hiçbir ad silinmedi |
| Yağmur (#30) | `styles/global.css`, `package.json` | Fraunces ve IBM Plex Mono paketleri eklendi, `@fontsource-variable/manrope` kaldırıldı | Hayır |
| Yağmur (#30) | `styles/base.css` | Zemin dokusu, başlık ağırlığı; yeni yardımcı sınıflar `.mono`, `.kicker`, `.perforation` | Hayır |
| Yağmur (#30) | `components/Panel.css`, `Button.css`, `Table.css`, `StatusBadge.css`, `PageHeader.css` | Yalnızca görünüm (gölge, köşe, tablo başlığı mono) | Hayır; sınıf adları aynı |
| Yağmur (#30) | `components/StatusBadge.tsx`, `PageHeader.tsx` | İsteğe bağlı yeni alanlar: `stamp`, `kicker`; `PageHeader.title` artık `ReactNode` | Hayır; eski çağrılar aynen çalışıyor |
| Yağmur (#30) | `auth/roles.ts`, `layouts/AppShell.tsx` | `MenuItem.end` alanı ve yeni sayfaların ikonları. Menü içeriği değişmedi; yeni bağlantı sayfası yazıldıkça ekleniyor | Hayır |
| Yağmur (#30) | `layouts/AuthLayout.tsx/.css` | Sol paneldeki üç ilke listesi yerine "Adil sınav, şeffaf karar." ve mühür (Yağmur'un Prompt B'si); form kartı ve alt çizgili alanlar. **`kicker` alanı zorunlu oldu**; dört giriş sayfasına eklendi | Evet, `AuthLayout` kullanan yeni sayfa `kicker` vermeli |
| Yağmur (#30) | `pages/auth/LoginPage.tsx` ve diğer üç giriş sayfası | Girişte açıklama satırı kaldırıldı, alt not kısaltıldı (Prompt B: "yazı çok az") | Hayır; testler aynı |
| Yağmur (#33) | `features/exam/QuestionCard.tsx`, `QuestionNavigator.tsx`, `ExamTimer.tsx`, `ExamStatusChips.tsx`, `ExamPage.tsx/.css` | Yalnızca görünüm (Prompt D, optik form): kenarda büyük soru numarası, harfli baloncuk seçenekler, altta minyatür cevap kâğıdı (yan sütun yerine), üstte 3px süre çizgisi (`ExamTimeLine`), durum noktaları, "Kaydedildi" bilgisi sunucu onayından sonra 1,2 sn görünüp sönüyor (eski sürekli "kaydedildi · saat" satırı yerine; bekleyen cevap sayısı yine sürekli görünüyor). "Tam ekrana geç" yalnızca ikon (adı ekran okuyucuda ve ipucunda). İzin kaldırılınca bulanık boş kâğıt üstünde izin kartı; **soru metni çizilmiyor** (S4 kuralı korunuyor). `useExamSession`, `useExamMonitoring` ve cevap kuyruğu değişmedi | Hayır; Yağmur'un ve Şeyma'nın sınav testlerinin hepsi değişmeden geçiyor |
| Yağmur (#30) | `layouts/AppShell.tsx/.css`, `components/BrandMark.css` | Yeni görünüm (K-39): lacivert geçişli yan menü, "Menü" başlığı, beyaz etkin öğe, "Tanıtımı yeniden göster", ilk girişte tanıtım penceresi, sayfa geçiş hareketi. Menü içeriği ve rol mantığı değişmedi | Hayır; kabuk testleri geçiyor |
| Yağmur (#30) | `components/PageHeader.tsx` | Yeni alanlar `breadcrumbs`, `info`; `kicker` artık tek öğeli yol çubuğu olarak gösteriliyor | Hayır |
| Yağmur (#30) | `layouts/AuthLayout.tsx` | `kicker` yeniden isteğe bağlı ve gösterilmiyor; sol panel yeniden üç ilke + başlık (Yağmur'un ilk sürümündeki ilkeler geri geldi) | Hayır |
| Yağmur (#30) | `pages/RoleHomePage.tsx` | Silindi; yerine gerçek ana sayfalar (yönetici: Sınavlar, değerlendirici: İncelemeler). `auth/roles.ts`'te yöneticinin ana sayfası `/admin/exams`, menüye beş yönetici sayfası eklendi | Hayır; yer tutucuydu |
| Yağmur (#30) | `App.test.tsx` | İki beklenti güncellendi: yöneticinin kökten düştüğü başlık "Yönetim" yerine "Sınavlar"; çıkış testinde `/api/auth/logout` ilk istek değil (ana sayfa önce sınavları istiyor), istekler arasında aranıyor | Davranış aynı, yalnızca ana sayfa gerçek |
| Yağmur (#32) | `features/preflight/PreflightPage.tsx`, `preflight.css` | Yol çubuğu ve "Neden bu adımlar?" bilgi kutusu; sağda "Sınava giriş kartı" (Prompt C'nin modern hâli): sınav adı, aday, süre ve adımlar. Adım göstergesi (`Stepper`) kartın içine dikey taşındı; adlar ve sıra aynı. Adım bileşenleri ve akış mantığı değişmedi | Hayır; sihirbaz testlerinin hepsi geçiyor |
| Yağmur (#33) | `features/exam/QuestionCard.tsx`, `ExamPage.css` | Kart içindeki "Soru 01 / 03" üst çubuktakini tekrarladığı için "3 sorudan 1." oldu; kenardaki soru numarası kalın | Hayır |
| Yağmur (#30) | `styles/base.css`, `layouts/AppShell.*`, `layouts/AuthLayout.*`, `main.tsx` | Koyu tema (K-42): `color-scheme`, mobil üst çubuk zemini tokenla, tema düğmesi, açılışta tema uygulanması | Hayır |
| Yağmur (#30) | `auth/roles.ts` | Bütün rollerin ana sayfası `/overview`; menülere "Genel bakış" ve "Platform hakkında", adaya "Kayıt fotoğrafı" eklendi | Hayır |
| Yağmur (#30) | `layouts/AppShell.*`, `components/PageHeader.*` | Renkli simge kutuları, daraltılabilir menü, sayfa başlığı bandı, hata sınırı (K-43) | Hayır |
| Yağmur (#30) | `App.test.tsx`, `pages/authPages.test.tsx` | Kökten ve girişten sonra beklenen başlık artık genel bakışın karşılaması ("Merhaba, Ayşe 👋", adı olmayan kullanıcıda "Hoş geldiniz 👋"); 403 ekranındaki "Ana sayfaya dön" `/overview`'e gidiyor | Davranış aynı, yalnızca ana sayfa değişti |
| Yağmur (#30) | `auth/RequireAuth.tsx`, `auth/tokenStore.ts` | K-44: rol uyuşmazlığında yönlendirme, belirteçler `sessionStorage`'da | Evet: K-35'teki iki karar değişti (gerekçe K-44'te) |
| Yağmur (#30) | `pages/profile/ProfilePage.*`, yeni `ProfileHero.tsx` | Profil kartı (avatar, ad, rol), simgeli hesap satırları; şifre formu aynı. Ekran okuyucu başlığı "Profil" | Hayır |
| Yağmur (#32) | `features/biometric/ReferencePhotoPage.*`, `referencePhoto.test.tsx` | Rıza açılır pencerede, sonra fotoğraf alanı; testler önce "Metni oku ve onayla"yı tıklıyor, beklenen gönderim aynı | Akış değişti, kurallar aynı |
| Yağmur (#32) | `features/exams/MyExamsPage.tsx`, `ExamCard.*`, `myExams.test.tsx` | Uyarı yerine eylem kartı ("Kayıt fotoğrafınızı yükleyin"); sınav bilgileri çip ve pencere kutusu | Hayır |
| Yağmur (#33) / Şeyma (S4) | `features/exam/examPage.test.tsx` | "Tarayıcıda kare saklanmaz" kontrolü: `sessionStorage`'da yalnızca oturum belirteci | Hayır; kontrolün amacı aynı |
| Şeyma (#34, S5) | `web/src/pages/ReviewExamsPage.tsx`, `ReviewSessionsPage.tsx`, `ReviewSessionPage.tsx`, `web/src/review/*`, `web/src/pages/review.test.tsx`, S5'in `web/src/api/review.ts`'i ve `global.css` ekleri | **Kaldırıldı** (Ayşe'nin kararı, 27 Kasım): S5 ile bu daldaki değerlendirici ekranları (`features/review/*`, Stitch 18–22) aynı adresleri ve aynı `api/review.ts` dosyasını kullanıyordu; birleşmede ikisi bir arada duramıyordu. Kalan ekranlar yeni tasarımda ve kullanıcı geri bildirimiyle düzeltilmiş olanlar. S5'in K-34'teki kuralları korunuyor: yalnızca `Reviewer`, karar yalnızca `AwaitingReview`'da, **yanlış alarm ve karar geri alınamadığı için önce onay** (yanlış alarm için onay penceresi bu birleşmede eklendi; karar basılı tutarak onaylanıyor), bildirimde liste yenileme ve toast, bağlanamazsa sessiz, saklama süresi dolmuşsa açıklama. `recharts` bağımlılığı kaldırıldı (grafikler SVG/CSS) | **Evet, Şeyma'nın kodu kaldırıldı.** Testlerindeki 20 davranışın hepsi `features/review/review.test.tsx`'e taşındı (aynı SignalR taklidiyle): liste ve rozetler, süzgeç/sıralama sorgusu, kendi sınavının bildirimi, başka sınavın bildirimini yok sayma, çıkınca bağlantıyı kapatma, atanmadığı sınavda sunucu mesajı, kanıt ve grafik, onaylı karar, vazgeçince istek yok, karar gerekmeyen/verilmiş oturum, onaylı yanlış alarm, not ekleme, çakışma mesajı, saklama süresi açıklaması, sınav listesi, boş liste, aday erişemez |
| Esma (#35, E5a) | `CandidateFlowE2ETests.cs`, `docs/entegrasyon-E5a.md` | Değişmedi; bu dalda da geçiyor. B-4 (rıza isteğinde `accepted`) bu dalda doğru | Hayır |
| Yağmur (K-35 kuralı) | `docs/MIMARI-KARARLAR.md` | K-35'teki "başlık üstüne küçük etiket konmaz" kuralı yeniden geçerli (K-39, modern yön) | Hayır |

---

## K-41 · Yönetici ekranları ve risk ayarları ucu (UI1, Stitch 23–32)

| Ekran | Adres | Bağlandığı uç |
|---|---|---|
| 25 Sınavlar | `/admin/exams` | `GET /api/exams`; durum erişim penceresinden (planlandı / erişime açık / son başlangıç geçti / sona erdi) |
| 26–29 Sınav düzenleyici | `/admin/exams/new`, `/admin/exams/{id}[/questions\|assignments\|risk]` | `POST/PUT/DELETE /api/exams`, soru ve atama uçları (E3), `GET /api/risk-settings` |
| 23–24 Kullanıcılar ve davet | `/admin/users` | `GET/POST /api/users`, `PATCH /api/users/{id}` (rol, pasife alma) |
| 30 Raporlar | `/admin/reports` | `GET /api/review/exams/{id}/sessions` (yönetici okur, K-31), rapor görünümü `/reports/exams/{examId}/sessions/{sessionId}`, PDF/Excel indirme |
| 31 Ayarlar | `/admin/settings` | Rıza metinleri (`GET /api/consent-texts/{type}`), sınav başına saklama süresi, risk değerleri özeti |
| 32 Denetim kaydı | `/admin/audit` | `GET /api/audit-logs` (işlem grubu, tarih aralığı, sayfa) |

- **Yeni uç `GET /api/risk-settings`** (`Manage`): `riskconfig.json`'daki oturum eşiği, tekrar ve süre ayarları ile her olay türünün ağırlığı, azalma katsayısı ve tek başına eşiği; ağırlığa göre sıralı. Salt okunur, değerler sunucunun skor hesabındakiyle aynı. Sınav başına düzenleme açık konu (S-30); ekranda "salt okunur, sınav başına ayar henüz yok" yazıyor.
- Ekranda uydurma ayar yok: "alternatif sınav yöntemi metni" ve "destek talebi" için uç olmadığından Ayarlar sayfasında gösterilmiyor.
- Yeni sınav yalnızca "Genel bilgiler" adımıyla açılıyor; kaydedilince sınavın adresine ve "Sorular" adımına geçiliyor. Adımların yanında ilerleme (soru sayısı, aday/değerlendirici sayısı).
- Kullanıcı kendi rolünü değiştiremez ve kendini pasife alamaz (ekranda "Siz"). Pasife alma yenileme belirteçlerini iptal ediyor; ekranda "oturumu en geç 15 dakika içinde kapanır" deniyor (erişim belirteci ömrü, K-20).
- Ortak desenler (filtre çipleri, arama, veri tablosu, seçim kutusu, form ızgarası) `web/src/styles/patterns.css`'te.

---

## K-42 · Koyu tema (UI1)

- Aynı token adları, koyu değerler: `theme.css`'te `:root[data-theme='dark']`. Bileşenler renk kodu yazmadığı için ek iş yok; lacivert yan menü ve tanıtım panelleri iki temada aynı.
- Tercih `lib/theme.ts`'te: açık, koyu ya da sistem (varsayılan). Tarayıcıda `aiguard.theme` anahtarıyla saklanıyor; "sistem"de işletim sistemi teması değişince sayfa da değişiyor.
- Tema `main.tsx`'te ilk çizimden önce uygulanıyor (CSP `script-src 'self'` satır içi betiğe izin vermediği için `index.html`'de değil); sayfa yanlış renkte açılıp sonra değişmiyor.
- Geçiş düğmesi (`ThemeToggle`) yan menünün altında ve giriş ekranının sağ üst köşesinde.

---

## K-43 · Genel bakış panelleri, platform hakkında ve yön bulma (UI1)

Kullanıcı geri bildirimi: "sitenin amacı belli değil", "nerede olduğumu anlamıyorum", "sayfalar şablon havasında ve dashboard olmalı".

| Karar | Ayrıntı |
|---|---|
| Her rolün ana sayfası `/overview` (genel bakış) | Aday: karşılama, sıradaki sınav ve açılışa kalan süre, hazırlık listesi (kayıt fotoğrafı gerçek durumdan), "sınav nasıl ilerler" adımları. Değerlendirici: bekleyen/karara bağlanan/tamamlanan sayıları, sınav bazında kuyruk, "incelemeye başla" (en çok bekleyen sınavın ilk dosyası). Yönetici: erişime açık ve planlanan sınav, aktif kullanıcı, karar bekleyen dosya, hızlı eylemler, sorusu olmayan sınav uyarısı, son 6 denetim kaydı. Bütün sayılar mevcut uçlardan; yeni uç yok |
| `/about` "Platform hakkında" (bütün roller) | Amaç, sinyal → açıklanabilir skor → insan kararı akışı, ilkeler (kararı insan verir, sürekli kayıt yok, açık rıza, saklama süresi, denetlenebilirlik, sıfır güven), roller, araştırma projesi. Metinler K-24…K-32 kararlarına dayanıyor; iddia yok |
| Sayfa başlığı şablonu (`PageHeader`) | Yumuşak geçişli bant, solda bölümün renkli simgesi (`IconTile`, `layouts/sections.ts`), yol çubuğu, başlık + "i", tek cümle açıklama, eylemler. Bölüm simgesi menüyle aynı; adres verilmezse yoldan bulunuyor. Değerlendirici paneli, dosya ve sihirbaz başlıkları da aynı bantta |
| Yan menü | Her bölüm kendi renginde simge kutusuyla; masaüstünde "Menüyü daralt" ile yalnızca simgeler kalır (adlar ipucunda), tercih `aiguard.sidebar.collapsed`. Telefonda çekmece |
| Tanıtım | Her rolde önce "AI-Guard nedir?" ve "Kararı insan verir", sonra role özel dört adım, sonunda "i" düğmesi ve Platform hakkında. Anahtar `aiguard.onboarding.<rol>.v2` (önceki tanıtımı görmüş kullanıcı yenisini bir kez görür) |
| Hata sınırı (`RouteErrorBoundary`) | Sayfa çizilirken ya da sayfa parçası yüklenemezken boş ekran yerine "Sayfa yüklenemedi / Sayfayı yenile". Yeni sürüm yayımlanınca eski parçanın bulunamaması da buraya düşer (yerelde, çalışırken paket kurulunca görülen boş sayfa hatası) |

---

## K-44 · Kullanıcı geri bildirimi turu: yetki, oturum, sadeleştirme (UI1)

| Karar | Ayrıntı | Önceki karar |
|---|---|---|
| Rolün açamadığı sayfa gösterilmez | `RequireAuth` rol uyuşmazlığında 403 ekranı yerine rolün ana sayfasına (`/overview`) yönlendiriyor. Başka rolün adresiyle giriş yapan da kendi ana sayfasına düşüyor (üç rolün "yanlış yerden başlaması" buydu) | K-35'teki "403 ekranı" kaldırıldı (`ForbiddenPage` kullanılmıyor) |
| Sayfa yenilenince oturum düşmez | Belirteçler sekmeye özel `sessionStorage`'da (`aiguard.session`): yenilemede kalır, sekme kapanınca silinir; `localStorage` kullanılmıyor. XSS'e karşı CSP `script-src 'self'` | K-35'teki "yalnızca bellek" |
| Site anlatımı tek yerde: tanıtım | "Platform hakkında" sayfası, panellerdeki "nasıl ilerler" bölümleri ve girişteki YM 491 satırı kaldırıldı. Tanıtıma "Bir daha gösterme" eklendi (seçilmezse bir sonraki girişte yeniden açılır, aynı oturumda açılmaz) | K-43 |
| "i" kutusu kesilmez | Kutu `document.body`'ye (portal) sabit konumla açılıyor; kart ya da başlık bandı onu kesemiyor | — |
| Form alanları yazarken bozulmaz | Sınav formunda tarih ve sayı alanlarının ham metni ayrı tutuluyor; değer yalnızca geçerliyken forma yansıyor (erişim penceresi ve saklama süresindeki "donma") | — |
| Aramalar takılmaz | Liste süzme `useDeferredValue` ile; kullanıcı tablosunda satır animasyonu yok | — |
| Kayıt fotoğrafı akışı | Önce "Önce açık rızanız gerekiyor" kartı; metin ve onay açılır pencerede; onaydan sonra sürükle-bırak fotoğraf alanı. Her yeni yükleme için rıza yeniden veriliyor | Yağmur'un satır içi rıza kutusu |
| Skor gerekçesi | Şelale yerine olay türüne göre sıralı yatay çubuk (tek renk, değer çubuk ucunda, üzerine gelince ayrıntı). "Seçilen olay" yerine "Olay ayrıntısı": açılışta en etkili olay seçili, yanlış alarm düğmesi bu kartta | — |
| Davet | Davet penceresi bağlantının 72 saat geçerli olduğunu ve e-posta gönderiminin henüz kurulmadığını (S-15) yazıyor | — |
| Aday raporu kaymaz | Rapor ızgarası ve bölümleri `minmax(0, 1fr)`; uzun sözcük (ör. boşluksuz not) satır kırıyor. Önce sayfa 18 bin piksele genişliyordu. PDF ve Excel indirme tarayıcıda denendi | — |
| Erişim penceresi | Başlangıç bitişi geçerse bitiş, pencerenin uzunluğunu koruyarak birlikte kayar | — |
| Boşluklar | Sayfa başlığı bandı, karşılama, kartlar sıkılaştırıldı; ana ekranlar 1440×900'de kaydırmadan sığıyor | — |
| Deneme verisi | `DevDataSeeder` aday1–aday12 (10 aday daha, hepsi örnek sınava atanmış); `DevDataSeederTests` sayıları `ExtraCandidates` ile | 2 aday |

Uçtan uca deneme (tarayıcı, gerçek API): giriş, yenilemede oturumun kalması, yazarak tarih/sayı girme, soru ekleme, aday ve değerlendirici atama, kaydedilen değerlerin doğruluğu (saklama 60, süre 45), raporlarda sınav seçme ve rapor açma, sınav listesinde arama: hepsi geçti.

Yerelde görülen yavaşlık: fotoğraf yükleme görüntü servisine gidiyor; servis çalışmıyorsa API 15 sn zaman aşımını bekliyor (`VisionFaceService`). Rıza geri alma ucu ölçüldü: 26 ms. Ekranda yükleme sırasında "birkaç saniye sürebilir" yazıyor.


---

## K-45 · Sınav sırası kamera analizi ve olay kuralları (D4)

S-20 kararı gereği kurallar API'de; vision durumsuz, her kare için yalnızca ölçüm dönüyor (`docs/contracts.md` 5. bölüm, v0.5). K-30'daki `PendingMediaAnalyzer` kaldırıldı; `IMediaAnalyzer`'ın uygulaması artık `CameraMonitor`. Kod: `Application/Monitoring/` (`CameraEpisodeTracker` kurallar, `CameraMonitor` kare akışı, `CameraEpisodeCloser` oturum bitişi ve temizlik, `CameraMonitorStorage` veritabanı ve kanıt), `Infrastructure/Vision/VisionFrameAnalysisService`, `Api/Monitoring/CameraMonitorSweepService`. Ses D5'te (K-52).

**Zamanlama** (oturum başına, sunucu saatiyle; ölçümün anı karenin alındığı an):

| Görev | Ne zaman | "Son kontrol" ne zaman ilerliyor |
|---|---|---|
| `face` + `pose` | Her kare | — |
| `phone` | Son telefon ölçümünden en az 3 sn sonra | Yalnızca `phone` sonucu geldiğinde |
| `identity` | Oturumun ilk karesinde, sonra son kimlik ölçümünden en az 60 sn sonra | Yalnızca `matched` true/false geldiğinde. `identity = null` (yüz yok), `INVALID_IMAGE` ya da servis hatasında ilerlemiyor; sonraki karede yeniden deneniyor |

Aynı anda gelen iki kare aynı kontrolü iki kez istemesin diye "istek yolda" işareti ayrı tutuluyor. Referans vektör oturumun ilk kimlik kontrolünde bir kez çözülüyor (`IFieldEncryptor`, `face-template:{userId}`), yalnızca bellekte duruyor ve oturum bitince ya da durum silinince sıfırlanıyor; diske ve günlüğe yazılmıyor. Şablon yoksa ya da çözülemiyorsa o oturumda kimlik kontrolü yapılmıyor.

**Olay kuralları ve bölümler**

| Olay | Başlar | Biter | confidence |
|---|---|---|---|
| `FACE_MISSING` | Art arda 3. `faceCount = 0` (başlangıç ilk kayıp) | `faceCount ≥ 1` | — |
| `GAZE_AWAY` | Seride 5. `gazeAway = true` | `gazeAway = false`, ya da 3. ardışık "yüz yok" | — |
| `MULTIPLE_FACES` | `faceCount ≥ 2` | `faceCount < 2` | — |
| `PHONE` | `phone.detected` | `detected = false`; telefon kontrolü olmayan kare bölüme dokunmuyor | Bölümdeki en yüksek telefon güveni |
| `IDENTITY_MISMATCH` | `matched = false` | `matched = true`; kontrolsüz kare ve `identity = null` bölüme dokunmuyor | `1 − en yüksek benzerlik` ([0, 1]) |

- **Bölüm bitince tek kayıt.** `CONNECTION_LOST` ve `PERMISSION_REVOKED`'daki kalıp (K-24, K-30): başlangıç anı tutuluyor, bitişte süresiyle bir kez `RecordSystemEventAsync`. EventService'te olay güncelleme yok; eşikte yazsaydık süre bilinmezdi. K-17'de de süren olay bitmeden azalmıyor. Bedeli: uzun bir bölüm panelde bitince görünüyor.
- `startedAt` = koşulun ilk ölçümü; `durationSec` = ilk ölçümden koşulun sağlandığı **son** ölçüme. Tek ölçüm 0 sn. Üç kapanış yolunda (koşul bitti, kareler kesildi, oturum bitti) aynı tanım geçerli ve süre şişmiyor. Üst sınır 3600 sn (EventService).
- **Bakış serisinde tekil yüz kaybı.** Serinin içindeki 1–2 ardışık `faceCount = 0` seriyi sıfırlamıyor, sürdürüyor, ama 5'e sayılmıyor: `G G 0 G G` olay değil, `G G 0 G G G` `GAZE_AWAY`. Bölümün süresine boşluk dahil. Seriden önce gelen kayıplar köprü değil. Gerekçe: D4 kamera denemesi (K-28), |yaw| ≈ 50–60°'de MediaPipe yüzü ara ara kaybediyor (1 → 0 → 1); sayaç sıfırlansaydı başını çok çeviren aday iki kuralın arasından kayabilirdi. Kayıp sırasında kafa yönü bilinmediği için sayılmıyor (tutucu). Yüz var ama kafa yönü yoksa (dönüşüm matrisi gelmedi; `yaw`, `pitch`, `gazeAway` üçü `null`) ölçüm aynı muameleyi görür: bakış serisinde sayılmaz, seriyi sıfırlamaz; yüz sayısı kuralları normal işler. Bakışı bilinmeyen ardışık ölçümler (yüz yok ya da kafa yönü yok) toplamda 3'e ulaşınca seri son G'de kapanır.
- Eşiğe ulaşmamış seri olay olmadan atılıyor.
- **payload** (görüntü ve vektör yok, birkaç yüz bayt; skorlar 4 basamak): hepsinde `measurements` ve `closedBy` (`condition` / `stale` / `sessionEnd`); `GAZE_AWAY` `faceLostMeasurements`, `poseMissingMeasurements`, `maxAbsYaw`, `maxAbsPitch`; `MULTIPLE_FACES` `maxFaces`; `PHONE` `maxConfidence`; `IDENTITY_MISMATCH` `minSimilarity`, `maxSimilarity`.
- **Kanıt karesi.** Vision'ın `evidenceFrame`'i çözülmüyor, yalnızca dolu olup olmadığına bakılıyor; saklanan kare API'nin aldığı ve biçimini doğruladığı baytlar. Bölümün ilk `evidenceFrame`'i olay yazılana kadar bellekte; yazılınca `IEvidenceStore` ile şifreli saklanıp `EvidenceFrame` olarak olaya bağlanıyor (saklama süresi sınavın `RetentionDays`'i). Bölüm başına en fazla bir kare; olay oluşmazsa kare saklanmıyor; kaydı yazılamayan dosya geri siliniyor (K-26).

**`MONITORING_GAP`.** Hata ayrımı VisionFaceService ile aynı (K-27): bağlantı hatası, zaman aşımı, 401, 503, 500, `VALIDATION_ERROR`, tanınmayan kod, sözleşmeye uymayan yanıt ya da ayarlanmamış servis anahtarı (`NOT_CONFIGURED`; kare anahtarsız gönderilmiyor) boşluk açıyor. Boşluk ilk başarılı yanıtta süresiyle **tek kayıt** olarak yazılıyor; her kare için olay yok. Payload: `component` (`camera`; ses boşlukları ayrı bölüm, `audio`, K-52), `failedFrames`, ilk hatanın `status` ve `code`'u, `closedBy` (`recovered` / `stale` / `sessionEnd`). Kareler arada 10 sn'den uzun kesildiyse boşluk son başarısız karede bitmiş sayılıyor; kesinti `CONNECTION_LOST`'un işi. **422 `INVALID_IMAGE` boşluk değil**: adayın karesi, kare atlanıyor, bölümleri ne kesiyor ne sürdürüyor. Tarayıcı isteği iptal ederse boşluk açılmıyor.

**Senkron çağrı, 3 sn zaman aşımı.** Tarayıcı bir önceki kare gitmeden yenisini göndermiyor (K-30). Bu yüzden:
- vision'ın gecikmesi (p95 ≤ 150 ms) yalnızca kare aralığına ekleniyor;
- vision yavaşlarsa kare hızı kendiliğinden düşüyor; kuyrukta biriken iş, bellek sınırı ve sıra sorunu yok;
- H3'te `/frames` yanıt süresi gerçek uçtan uca gecikmeyi gösteriyor (kuyruk bekleme süresini gizlerdi).

Zaman aşımı, kesilme (10 sn) ve bağlantı kesintisi (30 sn) eşiklerinin altında. `LastSeenAt` analizden önce yazıldığı için yavaş vision oturumu `Disconnected` yapmıyor. İstemci yüz uçlarından ayrı; oradaki 15 sn değişmedi. Olaylar `CancellationToken.None` ile yazılıyor; ölçülmüş bölüm tarayıcı iptaliyle kaybolmuyor.

**Bölümün kapandığı yerler**
1. Koşul bitti: sıradaki ölçümde, istek içinde.
2. Kareler kesildi: 10 sn başarılı ölçüm yoksa (izin bekliyor, bağlantı kesik, kamera durdu ya da vision uzun süredir yanıt vermiyor) temizlik turu (5 sn'de bir) açık bölümleri son ölçüme göre yazıyor. Uzun aradan sonra gelen ölçüm eski seriyi sürdürmüyor.
3. Teslim ve otomatik teslim: kapalı oturuma olay yazılamadığı için `SessionService.CompleteAsync` `ISessionMonitoringCloser.CloseSessionAsync`'i oturum satırı kilitliyken, aynı işlemde ve durum `Completed`'a geçmeden çağırıyor (izinsiz sürenin yazıldığı yer). `SessionService` ve `SessionTimekeeper`'a isteğe bağlı parametre olarak eklendi (Esma'nın onayıyla); verilmezse davranış aynı. İşlem geri alınırsa o anda saklanmış kanıt dosyası öksüz kalabilir; A5'teki saklama görevi kaydı olmayan dosyayı görmüyor, bilinen sınırlılık.
4. İptal (biyometrik rıza geri alındı): olay yazılmıyor. Temizlik turu kapanmış ve iptal edilmiş oturumların durumunu, vektör dahil, en geç bir tur içinde siliyor (AgentSignalMonitor'daki kalıp); BiometricEnrollmentService değişmedi.

**Durum ve temizlik.** Oturum başına durum API belleğinde, tek nesnede (`CameraMonitorStore`; API tek örnek, S-17); yeniden başlatmada açık bölümler kayboluyor. Erişim oturum başına kısa bir kilitle. Kilit vision çağrısı ve veritabanı yazımı sırasında **tutulmuyor**; tutulsaydı teslim (satır kilidi → bellek kilidi) ile kare (bellek kilidi → satır kilidi) kilitlenirdi. Oturum kapanınca durum "kapalı" işaretleniyor; yolda olan karenin geç gelen sonucu atılıyor. 2 dk kare gelmeyen ve açık bölümü olmayan oturumun durumu siliniyor. Kare akışı (`CameraMonitor`) ve kapatıcı depolamayı (şifreleyici) yalnızca kimlik vektörü ya da yazılacak bölüm gerektiğinde çözümlüyor; şifreleme anahtarı olmayan bilgisayarda kare, ses ve izin uçları ile teslim çalışıyor, kimlik kontrolü o oturumda kapanıyor (K-26).

**Eşikler** tek yerde: `CameraMonitorOptions` ("CameraMonitoring" bölümü; varsayılanlar contracts.md ile aynı). Değerler: 3 ve 5 ölçüm, telefon 3 sn, kimlik 60 sn, kesilme 10 sn, boşta silme 120 sn, zaman aşımı 3 sn, tur 5 sn. Tutarsız değerle (ör. kesilme ≤ zaman aşımı) API açılmıyor.

**Günlük.** Yalnızca oturum kimliği, olay türü, HTTP durumu ve hata kodu (K-27). Boşluk başına bir uyarı (açılışta) ve bir bilgi (dönüşte); her kare için yazılmıyor. Görüntü, vektör ve skor yazılmıyor.

**Sınırlılıklar.** Uzun bir bölüm değerlendirici panelinde ancak bitince görünüyor. API yeniden başlarsa açık bölümler yazılmıyor. Deney 2'de baş dönüklüğünde `GAZE_AWAY`/`FACE_MISSING` karışması bu kuralla yeniden ölçülmeli (K-28). Teslim işlemi geri alınırsa (ör. kayıt hatası) açık bölümler kaybolur ve oturumun kamera durumu en geç ~2 dk kapalı kalır; bu sürede kareler işlenmez. Teslimle aynı anda kapanan bir bölüm de kaybolabilir (milisaniyeler mertebesinde pencere). Temizlik turunda ya da kare isteğinde yazma hatası olursa o bölüm kaybolur; temizlik turu her oturumu kendi DI kapsamında (kendi DbContext'iyle) yazar, hata veren oturumu atlayıp günlüğe oturum kimliğiyle uyarı yazar, turun geri kalanı devam eder. Kimliğe özgü kalıcı bir doğrulama hatası olursa (ör. bozuk vektörle `VALIDATION_ERROR`) kimlik her karede yeniden istenir ve izleme boşluğa düşer; kayıtta vektör doğrulandığı için olasılığı düşük. Vision anahtarı olup şifreleme anahtarı olmayan yerel ortamda, bölüm yazılacağı zaman o kare isteği 500 alır (yalnızca yerel geliştirme; Docker ve CI anahtarı zorunlu tutuyor). *K-52'de daraldı: yalnızca kanıt karesi olan bölümde.*

## K-46 · Türkçe / İngilizce arayüz (UI1)

Kullanıcı isteği: "uygulamanın her yerine İngilizce–Türkçe özelliği gelsin".

| Karar | Ayrıntı | Gerekçe |
|---|---|---|
| Kütüphane yok | `web/src/i18n/`: `lang.ts` (geçerli dil, `useLang`, `setLang`), `messages.ts` (`defineMessages`, `useMessages`, `pick`, `live`) | Yaklaşık 1.300 metin için i18next gibi bir paket gerekmiyor; ana paket büyümesin |
| Metinler dosyanın yanında | Her bileşen kendi `messages` sözlüğünü iki dilde tutar; sık tekrar edenler `i18n/common.ts` ve `pages/auth/authCopy.ts` | Modüler: ekranı değiştiren kişi metnini de aynı yerde görür |
| Eksik çeviri derlenmez | `defineMessages({ tr, en })`'de İngilizce sözlük Türkçeyle aynı tipte olmak zorunda (`NoInfer`) | Unutulan anahtar CI'da yakalanır |
| Etiket eşlemeleri canlı | `ROLE_LABEL`, `EVENT_LABEL`, `ACTION_LABEL` gibi eşlemeler `live()` ile; okunduğu anda geçerli dili verir | Bu eşlemeleri okuyan onlarca dosya değişmeden kaldı |
| Dil değişince ağaç yeniden çizilir | `Root` (`src/Root.tsx`) `useLang` ile abone; durum korunuyor (giriş formuna yazılan e-posta kaybolmuyor; giriş kartının anahtarı başlık değil adres) | Düz işlevlerden okunan metinler de güncel dile geçsin |
| Tercih | `localStorage` `aiguard.lang`; yoksa tarayıcı dili Türkçe değilse İngilizce. `<html lang>` güncelleniyor (ekran okuyucu doğru telaffuz etsin) | Tema tercihiyle aynı yöntem (K-42) |
| Düğme | Yan menüde, giriş ekranının ve kabuk dışı sayfaların (404, oturum süresi doldu) sağ üstünde; öbür dilin kendi adıyla ("English" / "Türkçe") | Dili bilmeyen kişi de tanısın |
| Tarih ve sayı | `lib/format.ts` geçerli dile göre `tr-TR` / `en-GB` | — |
| Sunucu metinleri | API'nin ProblemDetails metinleri Türkçe. İngilizcede istemci, duruma göre İngilizce genel metin gösteriyor (`statusMessage`); bilinen durumlar (hatalı giriş, kilit, aynı e-posta, geçersiz bağlantı) ekranın kendi metniyle söyleniyor | Sunucuya çeviri eklemek ayrı bir işti (S-31); K-48 ile sunucu metinleri de isteğin dilinde geliyor |
| Hukuki metin | Aydınlatma ve rıza metinleri sunucudan Türkçe; İngilizcede altında "bağlayıcı olan Türkçe metin" notu ve `lang="tr"` | Rıza metninin resmî hâli tek |

Sınav ekranına dil düğmesi konmadı (aday yalnızca sınava odaklanır, K-37); sınav öncesinde seçilen dil sınavda da geçerli.

## K-47 · Giriş ekranı, koyu tema ve kurumsal hareket (UI1)

Kullanıcı isteği: Şeyma'nın "yanar dönerli" arka planı, soldan tanıtım ve sağdan giriş, ikisi de animasyonlu; koyu tema renklerinin düzeltilmesi.

| Karar | Ayrıntı | Gerekçe |
|---|---|---|
| Halkalı arka plan | `layouts/AuthOrbit.tsx`: Şeyma'nın S1'deki parlayan halkaları; iki köşede iç içe halkalar, üzerlerinde farklı hız ve yönde dönen ışık yayları ve ışıması, nefes alan yumuşak parıltı | Tek "an": göz alıcı ama kurumsal |
| Takılma yok | Dönüş ve nefes yalnızca `transform` / `opacity` (kompozitörde); bulanıklık katmanda bir kez çiziliyor. Hareket azaltma tercihinde durur | Giriş ekranı zayıf cihazda da akıcı |
| Giriş hareketi | Tanıtım soldan (başlık bulanıklıktan netleşerek), ilkeler sırayla; form kartı sağdan, üzerinden bir kez ince ışık geçer. Tanıtım uygulama açılışında bir kez oynar; giriş ekranları arasında yalnızca kart yenilenir | Her geçişte sol panelin yeniden oynaması yorucu |
| Telefonda | Sol panel yok; halkaların soluk sürümü kartın arkasında, dil ve tema düğmeleri yalnızca simge | — |
| Koyu tema | Zeminler düşük doygunlukta mürekkep tonu, üç katman (zemin < yüzey < vurgulu yüzey); yan menü ve karşılama bantları sayfayla aynı aileden; seçili menü öğesi beyaz hap yerine marka renginde hafif zemin | Önceki koyu temada parlak lacivert menü ile siyaha yakın sayfa iki ayrı uygulama gibi duruyordu |
| Kontrast | Koyu temada gövde metni 14.7:1, ikincil 8.0:1, soluk 5.8:1, düğme yazısı 4.7:1 (WCAG AA) | Ölçüldü |
| Menü göstergesi | Seçili öğenin zemini sayfa değişince bir öğeden ötekine kayar (motion `layoutId`, yay) | Kurumsal, kısa, tek bir yerde |
| Düzeltme | Genel bakıştaki "Hızlı eylemler" simgeleri uzun çubuk gibi esniyordu (simge de `span`'dı); iki temada da düzeldi | — |
| YM 491 satırı | Giriş panelinde yok (K-44 kararı korunuyor) | — |

Doğrulama: giriş ve şifremi unuttum ekranları 1440 ve 390 genişlikte, açık/koyu ve TR/EN (16 görünüm) için CLS 0, yatay taşma yok. Üretim paketi nginx'teki CSP başlığıyla açıldı; ihlal yok.

### Doğrulama kuralları (bu turda sıkılaştırılan)

- E-posta: zorunlu, en fazla 254 karakter, biçim; alandan çıkınca denetleniyor, düzeltildikçe hata kalkıyor. Giriş, şifremi unuttum ve davet aynı kuralı kullanıyor (`passwordRules.validateEmail`).
- Şifre alanları: en fazla 128 karakter; Caps Lock açıkken uyarı.
- Davet ve sıfırlama bağlantısı: kod base64url biçiminde değilse sunucuya gönderilmiyor; okunduktan sonra adres çubuğundan siliniyor (tarayıcı geçmişinde ve ekran paylaşımında görünmesin).
- Davette ad en az 2 karakter; aynı e-posta (409) alanın altında söyleniyor.
- Sınav formunda süre 1–600 dk, saklama 1–3650 gün; soruda aynı seçenek iki kez yazılamıyor.
- Ajansız / göstergeli devam gerekçesi en az 10 karakter.
- Denetim kaydında başlangıç tarihi bitişten sonraysa istek gönderilmiyor.
- Bütün gönderim düğmeleri istek sürerken ikinci kez çalışmıyor.

## K-48 · Sunucu metinlerinin dili (UI1)

Önyüz TR/EN olduğu hâlde hata başlıkları, ayrıntılar, ajan göstergesi uyarıları ve olay gerekçeleri yalnızca Türkçe geliyordu.

- **Dil başlıktan.** İstemci her istekte `Accept-Language: tr` ya da `en` gönderiyor. `UiLanguageMiddleware` en yüksek öncelikli `tr`/`en` etiketini seçip `ApiLanguage`'a istek boyunca (AsyncLocal) yazıyor. Başlık yoksa, tanınmıyorsa ya da istek dışındaysa (arka plan görevi, SignalR bildirimi, test) **Türkçe**. `CultureInfo` değişmiyor: sayı, tarih ve ayrıştırma bugünkü gibi; işletim sisteminin dili de etkilemiyor.
- **Metinler kodda Türkçe kalıyor.** İngilizce karşılıklar tek yerde: `Api/Localization/ServerTexts.cs` (birebir sözlük + değişkenli cümleler için kalıp). `ProblemDetails` oluşturulurken (`CustomizeProblemDetails`) istek İngilizceyse `title` ve `detail` çevriliyor; karşılığı olmayan metin Türkçe kalıyor, boşalmıyor.
- **Unutulmaz.** `ServerLocalizationTests` kaynak koddaki her sabit Türkçe hata metnini (`title:`, `detail:`, `Fail(...)`, `Invalid(...)`, `Error = ...`) tarıyor; İngilizcesi yoksa test kırılıyor. Yeni bir hata metni eklendiğinde `ServerTexts`'e de eklenmeli.
- **Ajan uyarıları** (`IndicatorAdvice`) iki dilde yazıldı. **Olay gerekçeleri** veritabanında Türkçe saklanıyor (kayıtlı değer değişmiyor); inceleme ve rapor yanıtında `ReasonFormatter.Localize` İngilizceye çeviriyor ("3. dakikada 8 sn telefon görüldü" → "In minute 3, for 8 s, phone seen").
- Sınav düzeyi CSV başlıkları da isteğin diline göre. Rıza metinleri sürümlü ve değiştirilemez olduğu için (K-32) bu kapsamda çevrilmedi; İngilizce rıza metni gerekirse ayrı bir sürüm olarak eklenmeli.

## K-49 · Yönetim özellikleri: e-posta, platform ayarları, davet, sınava özel risk, toplu rapor, bildirimler (UI1)

| Konu | Karar |
|---|---|
| Gerçek e-posta | `SMTP_HOST` tanımlıysa `SmtpEmailSender` (MailKit 4.18.2), değilse eskisi gibi `LoggingEmailSender`. Ayarlar ortam değişkeninden: `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_SECURITY` (`StartTls`/`Ssl`/`None`), `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` (host varken zorunlu, yoksa açılışta hata). 15 sn zaman aşımı; gönderim hatası loglanıyor, isteği bozmuyor (davet/sıfırlama yine 2xx, hesap varlığı sızmasın). Bağlantı loga yazılmıyor. Şablonlar (`EmailTemplates`) iki dilli, düz metin + HTML, ad ve bağlantı HTML kaçışlı |
| Platform ayarları | Tek satırlık `platform_settings` tablosu: alternatif sınav yöntemi metni (≤4000), destek e-postası ve telefonu, ajan indirme adresleri (Windows, macOS). `GET /api/platform-settings` her giriş yapmış kullanıcıya (aday alternatif yöntem ekranında okuyor), `PUT` yalnızca Admin (`Manage`). Adresler yalnızca `https://`, ≤500; telefon `^[0-9 +()\-]{3,40}$`; boş metin "ayarlanmadı" (null). Her değişiklik denetim kaydına (`settings.update`) |
| Son giriş | `users.last_login_at` başarılı girişte yazılıyor; `GET /api/users` dönüyor |
| Daveti yeniden gönder | `POST /api/users/{id}/invite` (Admin): yeni bağlantı üretir, eskisini geçersiz kılar, süresi yeniden 72 saat. Davet kabul edilmişse ya da kullanıcı pasifse 409; aynı kullanıcıya dakikada bir (`users.invite_sent_at`), erkense 429. Denetim: `user.invite_resend` |
| Sınava özel risk ayarı | `GET/PUT/DELETE /api/exams/{examId}/risk-settings` (Admin). Varsayılan `riskconfig.json`; sınav yalnızca farklı olan olay türlerini (`risk_settings.exam_id` dolu satırlar) ve isterse oturum eşiğini (`exams.risk_session_threshold`) saklıyor. Ağırlık 0–100, azalma 0–5/dk, tek başına eşik boş ya da 0–1000, oturum eşiği 1–1000. **Sınavda ilk oturum açılınca kilitli (409):** aynı sınavdaki adaylar aynı ayarla puanlanır, geçmiş skorların hangi ayarla hesaplandığını ayrıca saklamak gerekmez. Olay kaydı, inceleme ve rapor `ExamRiskService.EngineForExamAsync` ile oturumun sınavının motorunu kullanıyor. Denetim: `exam.risk_settings` |
| Sınav düzeyi rapor | `GET /api/reports/exams/{examId}` (`ReviewRead`, değerlendirici yalnızca atandığı sınav): atanan/başlayan/süren/tamamlanan/inceleme bekleyen/karar verilen sayıları, riskli oturum, ortalama ve en yüksek skor, ortalama doğru, karar dağılımı, olay türü sayıları, dakika başına olay yoğunluğu. `?format=Csv` bütün oturumlar tek dosya: UTF-8 BOM, `;` ayraç, `= + - @` ile başlayan hücreler `'` ile metne çevriliyor (CSV enjeksiyonu). Denetim: `report.exam_view` / `report.exam_export` |
| Bildirim zili | `GET /api/notifications`: ayrı tablo yok, her istekte güncel veriden türetiliyor, en fazla 20. Değerlendirici: atandığı sınavlarda inceleme bekleyen dosyalar. Admin: inceleme bekleyen sınavlar, yaklaşan ama sorusu ya da adayı olmayan sınavlar, süresi dolan davetler. Aday: açık ya da yakında açılacak sınavları, kayıt fotoğrafı yoksa uyarı. Okundu bilgisi istemcide (bildirim kimliği kararlı, ör. `review:{sessionId}`) |

Göç: `UI1_YonetimAyarlari` (`users.invite_sent_at`, `users.last_login_at`, `exams.risk_session_threshold`, `platform_settings`). Erişim matrisi testine yeni uçlar eklendi.

---

## K-50 · Açık konuların kapatılması (A5)

Açık konular listesinde arka uca kalan maddeler. Daha önce "ekip kararı" bekleyen üç madde (S-29, S-16, S-7) revize GAB'a göre karara bağlandı; her birinin dayandığı GAB maddesi aşağıda yazılı. Başka kartlara dokunan değişiklikler PR'da ayrıca listeli.

**S-29 · Sorular sunucuda da kamera karesine bağlı (GAB 3.3.2 "istemciye güvenmeme", FR-10, FR-17; K-24'e ek).** GAB, kamera izni yokken soruların gizlenmesini ve istemciden gelen hiçbir şeye doğrulanmadan güvenilmemesini istiyor; önyüzdeki gizleme tek başına bunu karşılamıyordu. `GET /api/sessions/{id}` soruları yalnızca `InProgress`'te ve son 15 saniyede (`SessionMediaRateLimiter.QuestionFrameWindow`) kamera karesi kabul edilmişse döndürüyor. Bilgi, hız sınırının zaten tuttuğu "son kabul edilen kare" anından (`ICameraPresence`); ek tablo ya da yazma yok. API yeniden başlarsa kayıt sıfırlanır, kareler saniyede bir geldiği için sorular birkaç saniyede geri gelir. Önyüz soruları bir kez alınca saklıyor ve ilk kare kabul edilince oturumu hemen yeniden okuyor (`useExamMonitoring`); kare kesilirse ekrandaki sorular kalıyor, kural yalnızca kamera hiç açılmadan soruların okunmasını engelliyor. Ayarla kapatılamıyor; entegrasyon testlerinde `TestApi` "kare var" kabul ediyor, kural `SessionQuestionGateTests`'te gerçek hız sınırıyla sınanıyor. **Tarayıcı denemesi** (Chrome, sahte kamera, yerel API): sınav ekranı açılınca oturum 0 soruyla döndü, ilk kare 202 ile kabul edildikten 50 ms sonra oturum yeniden okundu ve 3 soru geldi; sorular kamera açıldıktan yaklaşık 1 sn sonra (ilk karenin aralığı) ekranda.

**S-27 · Reddedilen istekler denetim kaydında (GAB 3.3.2: "Reddedilen istekler ve kritik işlemler denetim kaydına yazılmalı").** GAB istisna tanımlamadığı için **her** 401 ve 403 `access.denied` olarak yazılıyor (`AccessDeniedAuditMiddleware` → `AccessDeniedRecorder`); K-32'deki "tablo büyür" kaygısıyla süzme ya da atlama yapılmadı, büyümeyi GAB'ın veri yaşam döngüsündeki "denetim kayıtları 1 yıl sonra silinir" kuralı sınırlıyor. Ara katman yetkilendirmeyi sardığı için hem rol kuralının hem de denetleyicinin (ör. atanmadığı sınav) döndürdüğü reddi görüyor. Kayıtta durum kodu, yöntem, uç şablonu (`api/review/sessions/{sessionId}`) ve gerçek yol var; hedef türü `endpoint`. 403'te kullanıcı yazılıyor; 401'de belirteç doğrulanmadığı için kullanıcı boş, ekranda "Giriş yapmamış istek". IP adresi yazılmıyor (GAB istemiyor, kişisel veri). Kayıt yazılamazsa istek etkilenmiyor, günlüğe uyarı düşüyor. Denetim kaydı ekranında "Reddedilen istekler" süzgeci.

**S-8 · Kullanıcı silme talebi (KVKK m. 11): ayrı uç eklenmedi.** GAB'ın veri yaşam döngüsü tablosu her verinin ne zaman silineceğini tanımlıyor ve tabloda ayrı bir "silme talebi" satırı yok; kapsam dışına çıkmamak için yeni uç yazılmadı. Talep bugün şöyle karşılanıyor: biyometrik veri (yüz vektörü) aday rızasını geri alınca hemen siliniyor (FR-05, `DELETE /api/me/biometric-consent`); kanıt kareleri, olaylar, kararlar ve ajan göstergeleri sınavın saklama süresi sonunda; yüz vektörü son sınavdan 30 gün sonra; rıza ve denetim kayıtları 1 yıl sonra siliniyor (K-32). Yönetici hesabı pasife alabiliyor; pasif kullanıcının belirteçleri bir sonraki istekte reddediliyor. Ad ve e-posta, denetim kaydının ispat değeri için 1 yıllık süre boyunca tutuluyor. Ekip ayrı bir silme ya da anonimleştirme ucu isterse kart açılmalı; denetim kaydı değiştirilemediği için (K-10) anonimleştirme yalnızca `users` satırında yapılabilir.

**S-16 (ajan anahtarı) · `agent_pairings.encrypted_session_key` kaldırıldı (GAB nesne modeli ve FR-21; K-13).** GAB'ın nesne modelinde Ajan Eşleştirmesi yalnızca "oturum anahtarı özeti" tutuyor, FR-21 anahtarın yalnızca bellekte tutulmasını istiyor; şifreli anahtar sütunu ikisiyle de çelişiyordu. A1'de açılan sütun Y2'den beri hiç doldurulmuyordu; anahtar veritabanında yalnızca SHA-256 özetiyle (`session_key_hash`) tutuluyor (K-21). Göç `A5_AjanAnahtariSutunuKaldirildi` sütunu siliyor; sütun hep boş olduğu için veri kaybı yok, `Down` sütunu boş olarak geri açıyor. `AgentSignalServiceTests` artık sütunun olmadığını `information_schema`'dan doğruluyor. ER diyagramı güncellendi.

**S-25 · Yedekler en fazla 7 gün (GAB 3.3.8).** Kodla değil işletim kuralıyla: proje kendiliğinden yedek almıyor (Docker'da yalnızca `pgdata` birimi). Elle alınan yedeğin en fazla 7 gün tutulacağı, şifreli diskte saklanacağı ve kanıt karesi deposu yedeklenirse aynı kuralın geçerli olduğu README'nin "Veritabanı yedekleri" bölümünde yazılı.

**S-18 · VPN/veri merkezi IP listesinin kaynağı (FR-23, İstenen).** Repoya gerçek blok eklenmedi; liste denemeden önce doldurulacak. Önerilen kaynak, bulut sağlayıcılarının kendi yayımladığı resmî adres listeleri: AWS (`https://ip-ranges.amazonaws.com/ip-ranges.json`), Google Cloud (`https://www.gstatic.com/ipranges/cloud.json`), Microsoft Azure (haftalık yayımlanan "Service Tags" JSON dosyası). Bunlar ücretsiz, sağlayıcının kendisinden ve makine okunur; ticari VPN listeleri gibi lisans ya da doğruluk sorusu yok. Doldurma: her bloğun `Cidr`'ı ve `Label` olarak sağlayıcı adı (`"AWS"`, `"Google Cloud"`, `"Azure"`) `vpn-ip-blocks.json`'a yazılır, dosyanın başındaki yoruma kaynak ve indirme tarihi eklenir; `docker compose restart api` yeterli. **Sınırlılık:** bu listeler veri merkezini yakalar, ev ya da mobil IP kullanan ticari VPN'leri yakalamaz; VPN tespitinin asıl katmanı ajan (FR-20). Final raporunda böyle yazılmalı.

**S-7 · Yetkisi kısıtlı uygulama kullanıcısı (GAB 3.3.2 "veritabanı ve servis hesapları yalnızca gerekli izinlere sahip olmalı", zorunlu).** `docs/sql/uygulama-kullanicisi.sql` göçlerden sonra sahip kullanıcıyla çalıştırılıyor ve `aiguard_app` kullanıcısını açıyor: tablolarda yalnızca `SELECT/INSERT/UPDATE/DELETE`, şemada nesne oluşturma yok, sonraki göçlerin tabloları için varsayılan yetki; `audit_logs`'ta `UPDATE`, `consent_texts`'te `UPDATE/DELETE`, göç geçmişinde yazma geri alınmış. Şifre `psql` değişkeniyle veriliyor, betiğe ve çıktıya yazılmıyor. Böylece K-32'deki "sahip kullanıcı `REVOKE`'u geri alabilir" kaygısı da kapanıyor: uygulama sahip değil. **Docker Compose (E1b, Yağmur'un dosyası) değişti:** göçlerden sonra tek seferlik `db-user` servisi (postgres:16 imajı) betiği çalıştırıyor, `api` `aiguard_app` ile bağlanıyor ve `db-user` bitmeden başlamıyor; `migrate` sahip kullanıcıyla kaldı. Yeni değişken `APP_DB_PASSWORD` (`.env.example`'da). `tests/compose`'a kural testi eklendi. Docker'sız yerel geliştirme ve entegrasyon testleri sahip kullanıcıyla devam ediyor (K-09). API bu kullanıcıyla yerelde çalıştırılıp denendi; Docker'daki adımı CI'daki compose işi doğruluyor. Ayrıntı ve deneme sonucu: `docs/veritabani-kullanicisi.md`.

**Başka kartların dosyalarında yapılan değişiklikler.** Açık PR'larla çakışma yok (o sırada açık olan tek PR, #41 S6, yalnızca `agent/` ve yeni belgelere dokunuyor).

| Dosya (kart, kişi) | Değişiklik | Neden | Davranış değişti mi? |
|---|---|---|---|
| `SessionService.cs` (E4, Esma) | İsteğe bağlı `ICameraPresence`; `GetAsync` soruları yalnızca son 15 sn'de kare gelmişse veriyor | S-29 | Evet, yalnızca soruların ne zaman döndüğü. Durum makinesi ve diğer akış aynı; `ICameraPresence` verilmeyen testlerde eskisi gibi |
| `SessionMediaRateLimiter.cs` (S4, Yağmur) | `ICameraPresence`'ı uyguluyor (`HasRecentFrame`) | S-29 | Hayır; hız sınırı aynı |
| `useExamMonitoring.ts` (S4, Yağmur) | İlk kare kabul edilince oturum bir kez yeniden okunuyor | S-29; sorular 10 sn beklemesin | Hayır; kare/ses gönderimi ve izin akışı aynı |
| `examPage.test.tsx` (S3/S4) | İlk karede yeniden okuma testi eklendi | S-29 | Hayır |
| `TestApi.cs` (ortak) | Testlerde "kare var" kabulü | Mevcut testler kare göndermeden soruları okuyor | Hayır |
| `Agent.cs`, `AgentSignalServiceTests.cs` (A1/Y2) | `EncryptedSessionKey` kaldırıldı; test sütunun yokluğunu doğruluyor | S-16 | Hayır; sütun hiç kullanılmıyordu |
| `docker-compose.yml`, `.env.example`, `tests/compose` (E1b, Yağmur) | `db-user` adımı, api kısıtlı kullanıcıyla, `APP_DB_PASSWORD` | S-7 | **Evet:** herkesin `.env`'ine `APP_DB_PASSWORD` eklemesi gerekiyor; yoksa compose anlaşılır hatayla durur |
| `vpn-ip-blocks.json` (Y4, Yağmur) | Yalnızca yorum: kaynak ve tarih bilgisi | S-18 | Hayır |
| `AuditLogPage.tsx`, `auditLabels.ts` (UI1) | `access.denied` adı, "Reddedilen istekler" süzgeci, kullanıcısız kayıtta "Giriş yapmamış istek" | S-27 | Yalnızca yeni kayıt türünün gösterimi |

## K-54 · Deneme turu düzeltmeleri (30 Kasım, `feature/UI1-test-duzeltmeleri`)

*PR #45'te K-51 olarak birleşti; aynı gün Dilan'ın D5 PR'ı da K-51 ve K-52'yi, Y7a K-53'ü aldığı için numarası K-54 oldu. İçerik değişmedi.*

Ekibin 30 Kasım'da sitede kamerayla yaptığı denemede çıkan maddeler ("AI GUARD Son Notlar", 30.11.2026). Belirsiz dört madde (vesikalığı kimin yükleyeceği, kanıt videosu, "Ajan bekleniyor" yazısı, yeşil gösterge) Ayşe'ye soruldu; seçilen yol aşağıda.

**Kayıt fotoğrafını yönetici yüklüyor (K-27'yi değiştiriyor).** GAB ve K-27'de aday fotoğrafını kendisi yüklüyordu; ekip kararıyla vesikalığı artık yönetici yüklüyor.
- `POST /api/me/photo` kaldırıldı.
- Yerine iki uç geldi:
  - `POST /api/me/biometric-consent` (`{ textVersion }`, yalnızca aday): biyometrik açık rıza.
  - `POST /api/users/{id}/photo` (multipart `photo`, `Manage` policy, yani Admin): kayıt fotoğrafı.
- `DELETE /api/me/biometric-consent` (FR-05) aynen duruyor.
- **Rıza yine adaydan alınıyor ve fotoğraftan önce geliyor.** Yüz vektörünü çıkarmak da biyometrik veri işlemek sayılıyor (KVKK m. 6). Bu yüzden aday rıza vermeden yöneticinin yüklemesi 409 dönüyor ("Aday biyometrik açık rıza vermedi") ve fotoğraf görüntü servisine hiç gitmiyor. Şablon adayın en son verdiği, geri alınmamış rızaya bağlanıyor. Böylece `reference_face_templates.consent_record_id` zorunlu kalıyor ve şema değişmiyor.
- Aynı metne ikinci kez verilen rıza yeni kayıt açmıyor. Eski metin sürümüyle rıza alınmıyor (K-32).
- Denetim kaydı:
  - Rıza: `consent.grant`, aktör aday.
  - Fotoğraf: `biometric.enroll`, aktör yönetici; `NewValue`'da `candidateId` ve rıza sürümü.
- Süren sınavı olan adayın fotoğrafı değiştirilemiyor (409, K-27'deki kural).
- Listeler:
  - `GET /api/users`'a iki alan eklendi: `biometricConsent` ve `photoEnrolledAt`. Eski alanlar aynı.
  - `GET /api/me/biometric`'e `consentGiven` eklendi.
- Önyüz:
  - Yönetici kullanıcılar sayfasında aday satırında "Kayıt fotoğrafı" düğmesi ve fotoğraf durumu var.
  - Adayın "Kayıt fotoğrafı" sayfası artık yalnızca rıza, durum ve rızayı geri alma için.
  - "Sınavlarım", genel bakış ve sınav kartındaki "yükle" metinleri "Durumu gör" oldu.
- **Rıza metni:** Biyometrik aydınlatma metninin 2. sürümü (`kvkk-biometric-v2`) göçle eklendi (`UI1_BiyometrikRizaMetniV2`, K-32'deki kurala göre yeni sürüm göçle): "Sınav sorumlusunun sisteme yüklediği kayıt fotoğrafınızdan" ve fotoğrafın ancak rızadan sonra yüklenebileceği yazıyor; amaç, saklama, erişim ve haklar 1. sürümle aynı. 1. sürüme verilmiş rızalar geçerli kalıyor (etkin rıza sürüme bağlı değil); yeni rıza yalnızca 2. sürüme veriliyor. Önceden burada "yönetici Ayarlar'dan yeni sürüm yayımlamalı" yazıyordu.

**Fotoğrafta kırpma alanı.** Yönetici fotoğrafı seçince ya da kameradan çekince vesikalık oranında (3:4) bir kırpma alanı açılıyor.
- Fotoğraf sürüklenip yakınlaştırılıyor; oval, yüzün yerini gösteriyor.
- Klavyeyle de kullanılabiliyor: ok tuşları kaydırıyor, +/- yakınlaştırıyor.
- Kırpılan bölüm tarayıcıda JPEG'e çevrilip eskisi gibi küçültülerek gönderiliyor (S2).
- Kod: `features/biometric/PhotoCropper.tsx`, hesap `cropImage.ts`.

**Sınav ekranında kamera görüntüsü.** Sağ alt köşede adayın kendi görüntüsü duruyor. İzleme için açılan akışın aynısı gösteriliyor; ikinci bir kamera açılmıyor, gönderilen kareler değişmiyor. Görüntü yalnızca ekranda aynalı (K-45'teki işaret notu geçerli). Kod: `ExamCameraPreview.tsx`, akış `useExamMonitoring().stream`.

**Sınav tam ekranda.** Tarayıcılar tam ekranı yalnızca kullanıcı tıklaması anında açıyor.
- Bu yüzden "Yüzümü doğrula ve sınavı başlat" düğmesine basılınca tam ekran isteniyor. Doğrulama başarısız olursa tam ekrandan çıkılıyor.
- Sınav sırasında tam ekrandan çıkılırsa sorular gizleniyor ve "Tam ekrana dön" ekranı geliyor (izin ekranındaki bulanık kâğıt düzeni). Süre işliyor.
- Çıkış eskisi gibi `FULLSCREEN_EXIT` olarak kaydediliyor (K-30).
- Tam ekranı desteklemeyen tarayıcıda bu ekran çıkmıyor.
- Eski küçük "Tam ekrana geç" ikonu kaldırıldı.
- **Ekran kilidi (1 Aralık):** Sınav sürerken ve tam ekrandayken Esc tuşu kilitleniyor (Keyboard Lock API, Chrome ve Edge). Tam ekrandan çıkmak için Esc basılı tutulmalı, tek basış yetmiyor. Sınav bitince (teslim, süre bitti, oturum kapandı) kilit kalkıyor ve tam ekrandan kendiliğinden çıkılıyor; önceden sınav bittikten sonra da tam ekranda kalınıyordu. Tarayıcı Alt+Tab ve Windows tuşu gibi işletim sistemi kısayollarını engelleyemiyor; bunlar `TAB_BLUR` olarak kaydediliyor. Kod: `useExamLock` (`useBrowserState.ts`).

**Doğrulamada yeşil gösterge.** Kimlik doğrulama geçince kamera çerçevesi ve oval yeşile dönüyor ve "Kimliğiniz doğrulandı" yazısı çıkıyor. 1,2 sn sonra sınav ekranına geçiliyor. Renk tek başına anlam taşımıyor; yazı da var.

**"Ajan bekleniyor" yazısı kaldırıldı; ajan kendiliğinden eşleşiyor.**
- Eşleştirme adımı açılınca sayfa birkaç saniyede bir `127.0.0.1:47321/pair` adresine `no-cors` bir GET atıyor. İçerik okunmuyor, kod gönderilmiyor; yalnızca bağlantı kuruluyor mu diye bakılıyor.
- Ajan yanıt verirse eşleştirme aday düğmeye basmadan başlıyor ("Ajan bulundu, eşleştiriliyor").
- Ajan yoksa yazı "Ajan bu bilgisayarda bulunamadı" ve ne yapılacağı. Dönen simge yok.
- Kendiliğinden eşleştirme bir kez deneniyor; başarısız olursa hata gösteriliyor ve "Ajanla eşleştir" düğmesi duruyor.
- Ajan tarafında değişiklik yok.

**Değerlendirici paneli: karar bölümü ve risk grafiği geri geldi.** K-40'taki birleştirmede Şeyma'nın S5 ekranındaki iki bölüm yeni tasarıma geçmemişti; ekip bunları silinmiş gördü.
- **Karar bölümü artık her zaman görünüyor** ve sol sütunda, skor gerekçesinin altında duruyor (sağda olay ayrıntısı ve notlar); önceden sayfanın en altına tek başına düşüyordu:
  - Karar bekleyen dosyada eskisi gibi karar seçenekleri ve basılı tutarak onay.
  - Karar verilmişse kararın özeti.
  - İşaretsiz dosyada "Bu dosya için karar gerekmiyor" ve nedeni.

  Kural değişmedi: karar yalnızca işaretli, tamamlanmış oturumda (K-31, FR-27). Denemedeki oturumlar eşiğin altında kaldığı için (skor 6,8 ve 2,6) bölüm hiç çıkmamıştı.
- **"Risk skorunun zaman içindeki değişimi" ayrı bir grafik oldu.** S5'teki `RiskChart`'ın karşılığı, ama `recharts` yerine SVG (K-40'ta bağımlılık kaldırılmıştı). Üzerine gelince o anki ölçüm görünüyor; ekran okuyucu için tablo da var.
- **Kanıt kareleri galerisi eklendi.** Oturumdaki bütün kareler tek bölümde; kareye tıklayınca olay seçiliyor.

**Kanıt videosu yok, kanıt kare (K-26 değişmedi).** "Kanıt videosu çekilmiyor" notu incelendi:
- Sistem tasarım gereği olay başına tek kare saklıyor; video kaydı GAB'da yok.
- Denemede kare hattı çalışıyordu: aday3'ün telefon olayında JPEG kare kayıtlı ve imzalı bağlantıyla açılıyor.
- aday1'in oturumunda kamera olayı olmadığı için kare de yoktu.

Galeri ve açıklama metni ("video kaydı yapılmaz") bu yüzden eklendi.

**Başka kartların dosyalarında yapılan değişiklikler.** Açık PR'larla çakışma yok.

| Dosya (kart, kişi) | Değişiklik | Neden | Davranış değişti mi? |
|---|---|---|---|
| `BiometricEnrollmentService.cs`, `BiometricsController.cs` (A3, Ayşe) | Rıza ve fotoğraf ayrıldı; aday ucu kaldırıldı | Vesikalığı yönetici yüklüyor | **Evet:** `POST /api/me/photo` yok |
| `UsersController.cs`, `UserService.cs`, `UserModels.cs` (E2/E6) | Fotoğraf ucu; listede iki yeni alan | Aynı | Yalnızca ekleme |
| `ServerTexts.cs` (UI1) | Yeni metinlerin İngilizcesi; kullanılmayan aday metinleri çıktı | K-48 kapsama testi | Hayır |
| Biyometri entegrasyon testleri, `CandidateFlowE2ETests.cs` (A3, E5a) | Yeni akışa göre: aday rıza verir, yönetici yükler | Uç değişti | Sınanan davranış aynı (FR-04, FR-05, K-27) |
| `ReferencePhotoPage.tsx`, `referencePhoto.test.tsx`, `api/profile.ts` (S2/UI1, Yağmur, Şeyma) | Aday sayfası yalnızca rıza ve durum | Aynı | Evet, aday artık yükleyemiyor |
| `PhotoPicker.tsx` (S2) | Değişmedi; yönetici penceresinde kullanılıyor | — | Hayır |
| `ExamPage.tsx`, `ExamInterruptions.tsx`, `useExamMonitoring.ts`, `ExamPage.css` (S3/S4, Yağmur, Şeyma) | Kamera önizlemesi, tam ekran ekranı; akış önizlemeye açıldı | Deneme notu | Kare/ses gönderimi, izin akışı aynı; `examPage.test.tsx`'in 26 testi değişmeden geçiyor |
| `IdentityStep.tsx`, `CameraView.tsx/.css` (S2, Yağmur) | Doğrulama tıklamasında tam ekran; yeşil durum (`verified`, isteğe bağlı) | Deneme notu | Hayır; eski çağrılar aynı |
| `AgentStep.tsx`, `api/agentPairing.ts`, `preflight.test.tsx` (S3/Y1) | Ajan yoklaması ve kendiliğinden eşleştirme; eşleştirme testi düğmesiz akışa göre, "bulunamadı" testi eklendi | Deneme notu | Evet: ajan açıksa eşleştirme kendiliğinden |
| `SessionDetailPage.tsx`, `review.css`, `review.test.tsx` (S5) | Karar bölümü her zaman, risk grafiği, kanıt galerisi; "karar gerekmeyen" testi yeni metne göre | Deneme notu | Karar kuralı aynı |
| `MyExamsPage.tsx`, `ExamCard.tsx`, `examStatus.ts`, `CandidateOverview.tsx`, `SettingsPage.tsx` ve iki test (UI1, Yağmur) | Yalnızca metin | Fotoğrafı yönetici yüklüyor | Hayır |

---

## K-51 · Sınav sırası ses analizi: ses çözme ve konuşma kararı (D5)

Görüntü servisinin `/internal/analyze/audio` ucu (`docs/contracts.md` 6. bölüm, v0.6). Kod: `vision/app/audio.py` (çözme), `vision/app/audio_service.py` (karar). Olay kuralı (`SPEECH`) ve ses gelmeyen oturum (S-24) api'nin D5 parçasında (K-52).

| Karar | Gerekçe |
|---|---|
| Silero VAD, onnxruntime ile (`silero_vad.onnx` v6.2.3); torch ve torchaudio yok | K-28'deki model ve paket seçimi; imaj küçük kalıyor |
| WebM/Opus ve WAV tek yoldan, PyAV (`av==18.1.1`) ile bellekte çözülüyor; 16 kHz'e `AudioResampler` ile iniyor | FFmpeg wheel'in içinde, apt paketi gerekmiyor. Python 3.11'deki `wave` float ve WAVE_FORMAT_EXTENSIBLE WAV'ı açamıyor; `soundfile` ikinci bir native bağımlılık olurdu. PyAV BSD-3, gömülü FFmpeg LGPL-3.0+ (`--enable-gpl` yok) |
| Demuxer biçime göre zorla seçiliyor (`matroska` / `wav`), veri `BytesIO`'dan okunuyor; ilk baytlar `format` ile uyuşmalı; codec beyaz listesi (Opus / PCM) | FFmpeg biçimi kendisi tahmin etmiyor (ör. çalma listesi biçimleri dosya ya da ağ okuması yapabilir); geçici dosya yok |
| Çözme akış hâlinde, süre 10 sn'yi geçince kesiliyor (`INVALID_AUDIO`); `chunk` en fazla 256 KiB (`VALIDATION_ERROR`) | api'deki 256 KiB sınırı (K-30); 256 KiB'lık düşük bit hızlı Opus dakikalarca ses taşıyabilir |
| Stereo kanallar eşit ağırlıkla ortalanıyor | FFmpeg'in mono'ya indirmesi kanalları −3 dB ile topluyor; aynı sesli iki kanal 1,41 kat yükseliyordu |
| `prob` = art arda `k` penceredeki en düşük olasılıkların en büyüğü (`k = ⌈min_speech_sec / 32 ms⌉`); `speech = prob ≥ vad_threshold` | Tek bir gürültü penceresi yanlış alarm üretmesin; aynı zamanda sözleşmedeki `speech = prob ≥ vad_threshold` cümlesi birebir geçerli kalıyor. Pencerelerin en yükseği alınsaydı "prob 0,9 ama speech false" çelişkisi çıkardı |
| `vad_threshold: 0.5`, `min_speech_sec: 0.25` | Silero'nun `get_speech_timestamps` varsayılanları (`threshold=0.5`, `min_speech_duration_ms=250`). Histerezis (`threshold − 0,15`) kullanılmıyor; sözleşmedeki eşitliği bozardı. Kart bu ayara `speech_threshold` diyor; sözleşmedeki ve config'deki ad korundu |
| Silero durumu her istekte sıfırlanıyor | Vision durumsuz (S-20); parçalar farklı işçilere gidebiliyor |

**Kabul ölçümü.** Konuşma örneği Silero VAD deposunun kendi test kaydı (`tests/data/test.wav`, MIT, 60 sn, 16 kHz mono); repoya girmiyor, `scripts/download_models.py --test-audio` sha256 ile indiriyor (CONTRIBUTING.md). Kayıt 1 sn'lik parçalara bölünüp uca WAV ve tarayıcıdaki gibi WebM/Opus (32 kbps) olarak gönderildi. Etiketler kaydın tamamı Silero'dan durum taşınarak tek akış hâlinde geçirilerek belirlendi.
- Konuşma parçaları: WAV 53/53, WebM 53/53. Kayıttaki oda sesi (4 sn, −48…−57 dB): 0/4 yanlış alarm. WAV ve WebM 60 parçanın hepsinde aynı kararı verdi.
- Kodda üretilen sessizlik ve gürültüler (dijital sessizlik; beyaz, pembe, kahverengi gürültü −60…−30 dBFS; 50 Hz uğultu; tıklama; klavye) ve 200 rastgele tohumlu parça: yanlış alarm yok, en yüksek `prob` 0,012.
- İşlem süresi: ortalama ~11 ms, p95 ≤ 13 ms (i5-12450H, pilde, `VISION_ORT_THREADS=1`).

**Sınırlılıklar.** Sentetik gürültülerin hiçbiri tek bir pencerede bile 0,5'e ulaşmadı; 250 ms kuralını kayıttaki 3–4 pencerelik kısa parçalar sınadı (ikisi de elendi). Bu kuralın bedeli: 250 ms'den kısa konuşma tek başına `speech` üretmiyor; sürekli konuşma komşu parçalarda yakalanıyor. Konuşma örneği tek bir konuşmacının temiz İngilizce kaydı; Türkçe konuşma ve fısıltı Deney 2'de bu eşikle ölçüldü (`docs/deney2/sonuclar.md`); eşiğin yeniden ayarı ve farklı ortam sesleri (TV, sokak, başka biri) **gelecek çalışma**. Eşik değişirse yalnızca `config.yaml` değişir. Tarayıcı kaydı her parçada yeniden başlattığı için parçalar arasında birkaç ms kayboluyor ve her parça Opus kodlayıcı gecikmesiyle başlıyor; ölçümde etkisi görülmedi.

---

## K-52 · Sınav sırası ses analizi: SPEECH olayı ve ses gelmeyen oturum (D5, api)

S-20 gereği kurallar API'de; vision her ses parçası için yalnızca ölçüm dönüyor (`docs/contracts.md` 6. bölüm, K-51). `CameraMonitor.AnalyzeAudioAsync` artık boş değil. Kod: `Application/Monitoring/` (`SpeechEpisodeTracker` SPEECH kuralı, `AudioPresenceTracker` S-24, `MonitoringGap` kaynağa göre boşluk), `Infrastructure/Vision/VisionAudioAnalysisService`. Oturum durumu, kilit, kapanış, temizlik turu ve tembel depolama D4'teki mekanizmalar (K-45); ses için ayrı store, kapatıcı ya da arka plan görevi yok.

**Vision istemcisi.** Kare istemcisinin kalıbı: ayrı HttpClient, 3 sn zaman aşımı (`VisionTimeoutSeconds`), `ts` InvariantCulture, anahtar yoksa istek gönderilmiyor (`NOT_CONFIGURED`). `format` parçanın ilk baytlarından (`webm` | `wav`, K-30). Yanıt doğrulanıyor: aynı `sessionId`, `prob` [0, 1], `durationSec` (0, 10], `speechSec` [0, durationSec], `speech = false` iken `speechSec = 0`; uymayan yanıt sözleşme hatası.

**SPEECH**

| Kural | Gerekçe |
|---|---|
| Art arda en az 2 parçada (`SpeechMinChunks`) `speech = true` olunca bölüm başlar; `speech = true` sürdükçe devam eder, `speech = false` gelince biter; eşiğe ulaşmamış seri atılır | Tek parçalık konuşma (öksürük, tek kelime) olay değil; ekip kararı. Vision'daki 250 ms kuralı parçanın içini, bu kural parçalar arasını süzüyor |
| Parçanın aralığı `[alınma anı − durationSec, alınma anı]`; `startedAt` ilk konuşma parçasının başı, süre son konuşma parçasının alınma anına kadar | Tarayıcı parçayı kayıt bitince gönderiyor; iki parçalık konuşma ~2 sn. Kameradaki ölçüm anlık, ses parçasının kendi süresi var |
| `confidence` bölümdeki en yüksek `prob` | PHONE'daki gibi en güçlü kanıt |
| `payload`: `chunks`, `speechSec` (toplam), `maxProb`, `closedBy` (`condition` / `stale` / `sessionEnd`); ses saklanmıyor | K-16; birkaç yüz bayt |
| 422 `INVALID_AUDIO` ve servis hatası bölümü ne kesiyor ne sürdürüyor | Adayın parçası / sistemin sorunu; INVALID_IMAGE ile aynı (K-45) |
| 10 sn ses ölçümü gelmezse açık bölüm son konuşma parçasına göre kapanıyor (`stale`); uzun aradan sonraki parça eski seriyi sürdürmüyor | K-45'teki kesilme kuralı |
| Önceki ölçümden eski parçanın sonucu yok sayılıyor | Tarayıcı ses parçasını öncekini beklemeden gönderiyor (`useExamMonitoring`); iki istek yolda olabilir, sonuçlar ters sırada gelebilir |

**Ses için MONITORING_GAP.** Hata ayrımı kameradakiyle aynı: bağlantı hatası, zaman aşımı, 401, 503, 500, `VALIDATION_ERROR`, tanınmayan kod, sözleşmeye uymayan yanıt, `NOT_CONFIGURED`. İlk başarılı yanıtta süresiyle tek kayıt. **Kamera ve ses ayrı bölüm**; payload'daki `component` (`camera` / `audio`) kaynağı söylüyor. İkisi ayrı düzeliyor; tek bölüm olsaydı kamera düzelince süren ses boşluğu kapanmış görünürdü. Vision tamamen çökerse iki olay yazılıyor; ağırlık 0 (K-17), yalnızca `MonitoringGap` işareti. Payload: `component: "audio"`, `failedChunks`, ilk hatanın `status` ve `code`'u, `closedBy` (`recovered` / `stale` / `sessionEnd`).

**S-24: kareler geliyor, ses gelmiyor.** Tarayıcı WebM/Opus kaydedemiyorsa ses göndermiyor; değiştirilmiş bir istemci de sesi kesebilir.
- Başlangıç noktası: son alınan ses parçası ya da kare akışının (yeniden) başladığı an, hangisi yeniyse. Parçanın analiz sonucu önemli değil (INVALID_AUDIO ve servis hatası da "ses geldi" sayılıyor; o boşluk ayrı).
- Bir kare geldiğinde başlangıç noktasından bu yana `AudioMissingAfterSeconds` (10 sn) geçtiyse ses kaynaklı MONITORING_GAP açılıyor (sınır değerde açılır); başlangıcı başlangıç noktası. 10 sn: 1 sn'lik parçanın çok üstünde, kesilme süresiyle aynı, kesinti eşiğinin (30 sn) altında.
- Ses gelince süresiyle tek kayıt (`recovered`); kareler 10 sn kesilirse (`stale`) ya da oturum biterse (`sessionEnd`) son karede kapanıyor. Payload: `component: "audio"`, `code: "NO_AUDIO"`, `framesWithoutAudio`, `status: null`, `closedBy`.
- Kare de gelmiyorsa açılmıyor; bu CONNECTION_LOST'un işi.
- **PERMISSION_REVOKED ile çakışmıyor.** Kamera ya da mikrofon izi biterse tarayıcı kare ve sesi birlikte durdurup `granted: false` gönderiyor; oturum PermissionPending'e geçiyor, kareler 409 alıyor. Açık ses boşluğu son karede, yani izin kalkmadan önce kapanıyor. Dönüşte kare akışı yeniden başladığı için sayaç sıfırlanıyor, izinsiz süre ses boşluğuna eklenmiyor. `SessionService` değişmedi.
- Tarayıcıda WAV'a dönüştürme yapılmadı (web'e dokunulmadı); sesi gönderemeyen tarayıcı artık panelde ses boşluğu olarak görünüyor.

**Eşzamanlılık.** Kare ve ses aynı oturum durumunu (`CameraSessionState`) ve aynı kısa kilidi kullanıyor; kilit vision çağrısı ve veritabanı yazımı sırasında tutulmuyor (K-45). Ses yanıtı beklenirken kare, kare yanıtı beklenirken ses işleniyor. Kapanmış oturuma geç gelen ses sonucu atılıyor. Kapanan S-24 boşluğu analizi beklemeden yazılıyor; analiz hatası ya da tarayıcı iptali onu kaybettirmiyor. Olaylar `CancellationToken.None` ile yazılıyor.

**Kapanış ve temizlik.** Teslim ve otomatik teslimde `ISessionMonitoringCloser` açık SPEECH bölümünü ve iki ses boşluğunu da yazıyor (aynı işlem, oturum kapanmadan). Temizlik turu kesilen ses bölümlerini yazıyor. Boşta silme ses parçasını da etkinlik sayıyor ve açık ses bölümü olan durumu silmiyor. İptal edilen oturumda olay yazılmıyor.

**Anahtarsız ortam (D4'teki gizli hata düzeltildi).** `CameraMonitorStorage` kanıt deposunu ve şifreleyiciyi constructor'da alıyordu, ikisi de şifreleme anahtarı istiyor. Vision ve şifreleme anahtarı olmayan ortamda NOT_CONFIGURED boşluğu teslimde yazılırken depolama çözümlenemiyor, teslim 500 veriyordu; ses gelince bu her oturumda olacaktı. Artık ikisi yalnızca kanıt karesi ya da vektör gerektiğinde çözümleniyor; SPEECH ve MONITORING_GAP anahtarsız yazılıyor. K-45'teki "şifreleme anahtarı olmayan ortamda bölüm yazılırken 500" sınırlılığı yalnızca kanıt karesi olan bölümler için geçerli.

**Eşikler** `CameraMonitorOptions`'ta ("CameraMonitoring" bölümü; ad, mevcut ayarlar bozulmasın diye değişmedi): `SpeechMinChunks` 2, `AudioMissingAfterSeconds` 10. Tutarsız değerle (parça < 1, ses eşiği ≤ 1 sn) API açılmıyor.

**Günlük.** Yalnızca oturum kimliği, olay türü, HTTP durumu ve hata kodu (K-27). Ses boşluğu başına bir uyarı ve bir bilgi; ses, olasılık ve skor yazılmıyor.

**Sınırlılıklar.** Uzun konuşma panelde ancak bitince görünüyor. API yeniden başlarsa açık bölümler yazılmıyor. Konuşmacı ayrımı yok: adayın soruyu kendi kendine okuması da SPEECH; gürültülü ortamda art arda iki parça yanlış alarm verebilir. Deney 2 mevcut eşiklerle ölçüldü (K-61, `docs/deney2/sonuclar.md`); eşiklerin, `SpeechMinChunks`'ın ve `riskconfig.json` ağırlığının yeniden ayarı **gelecek çalışma**. Vision yavaşsa ters sırada gelen bir parçanın sonucu atılıyor (bölüm sürüyor, yalnızca o parça sayılmıyor).

---

## Kartlarda geçmeyen GAB kuralları

Trello kartları güncel GAB'a göre yazıldı, ama aşağıdaki kurallar kart metinlerinde geçmiyor. İlgili kartı uygularken bunlar da kapsama dahil.

### E4 · Sınav oturumu durum makinesi

*E4'te uygulandı (K-24): rıza reddi hakkı tüketmiyor, iptal geçişleri tabloda, uzun kesinti `CONNECTION_LOST` süresiyle, kesinti sonrası dönüş `ResumeAfterReconnectAsync` ile. Rıza, doğrulama ve izin uçları A3/S4'te.*

- **Rıza reddi oturum hakkını tüketmez (FR-10).** Rıza Bekliyor durumunda aday rızayı reddederse oturum `Cancelled` olur ve aday alternatif yönteme yönlendirilir. Hak kullanılmış sayılmaz; aynı aday sonra yeni oturum açabilir. Veritabanı buna hazır: tek oturum indeksi iptal edilen oturumları saymıyor (K-11). `ExamAssignment.AttemptUsedAt` yalnızca oturum gerçekten başladığında doldurulmalı; doluysa yeni oturum açılmamalı.
- **Sınav sırasında biyometrik rıza geri alınırsa oturum iptal olur (FR-05).** `InProgress`, `PermissionPending` veya `Disconnected` durumundaki oturum `Cancelled`'a geçer, izleme durur, işlem denetim kaydına yazılır.
- **Uzun kesinti (FR-26).** 5 dakikadan uzun bağlantı kesintisi yüksek ağırlıklı bir olay üretmeli. Ortak olay listesinde bunun için ayrı bir tür yok (S-13); karar verilene kadar kesinti `CONNECTION_LOST` olarak, süresiyle birlikte yazılmalı.
- **İzin Bekliyor süresi (FR-17).** İzin yeniden verilince izinsiz geçen süre `PERMISSION_REVOKED` olayı olarak, `DurationSec` ile kaydedilmeli. Olay oturuma `PermissionGap` işaretini kendiliğinden koyuyor (K-17). *S4'te uygulandı (K-30): süreyi sunucu ölçüyor.*
- **Kesinti sonrası doğrulama (FR-26).** Aday döndüğünde canlılık testi ve yüz eşleştirmesi tekrar yapılmalı; oturum hakkı yenilenmez. Doğrulama `VerificationKind.Reconnect` ile kaydedilir.

### A3 · Kayıt fotoğrafı ve doğrulama

- **Rıza geri alma oturumu da etkiler (FR-05).** Biyometrik rıza geri alınınca yüz vektörü silinir. Aday o sırada sınavdaysa oturum iptal edilir. *A3'te yapıldı (K-27).*
- **Kayıt fotoğrafı yoksa sınav başlamaz (FR-04).** Oturum başlatılırken adayın `ReferenceFaceTemplate` kaydı kontrol edilmeli. *A3'te oturum rızası adımında kontrol ediliyor (K-27).*

### A4 · Rapor API'si ve inceleme bildirimleri

*A4'te uygulandı (K-31): liste ucu `pendingCount` dönüyor, varsayılan sırada işaretli oturumlar skordan bağımsız önde.*

- **İnceleme bekleyen oturum sayısı (FR-29).** Değerlendirici panelinde, atandığı sınavlarda incelenmeyi bekleyen (riskli veya işaretli, henüz kararı olmayan) oturum sayısı gösterilmeli. Liste ucuyla birlikte bu sayı da dönmeli.
- **İşaretli oturumlar skordan bağımsız listelenir (FR-27).** Listede öne çıkarma `Flags` içinde `Risky`, `NoAgent`, `Indicated`, `PermissionGap` veya `MonitoringGap` olmasına göre yapılmalı, yalnızca skora göre değil.

### S5 · Değerlendirici inceleme paneli

- **İnceleme bekleyen oturum sayısı panelde görünmeli (FR-29).** Sayıyı A4 sağlayacak.
- **İşaretler ayrı ayrı gösterilmeli (FR-27).** Riskli, ajansız, göstergeli, izinsiz süre ve izleme kesintisi işaretleri listede rozet olarak görünmeli.

---

## K-53 · Ajanın saati sunucu saatine göre (Y7a)

Y7a sanal makine denemesinde adayın saati kaymışsa bütün sinyallerin reddedildiği görüldü (S-33). Sunucunun 30 sn kuralı tekrar saldırısına karşı doğru; düzeltme ajanda.

| Karar | Gerekçe |
|---|---|
| Ajan her sunucu yanıtındaki (eşleşme ve sinyal, ret dahil) HTTP `Date` başlığından `sunucu − yerel` farkını ölçüyor ve imzadaki `ts`'i buna göre veriyor (`Agent.Core/Signals/ServerClock`) | Adayın saati yanlış diye sinyalleri reddedilmesin, göstergeler kaydedilsin. `Date` her yanıtta var; API'ye alan eklemek gerekmedi |
| 2 sn'nin altındaki farklar yok sayılıyor | `Date` saniye çözünürlüklü ve istek süresi kadar gecikmeli; doğru saatli bilgisayarda zaman sıçramasın |
| Fark yalnızca TLS ile gelen sunucu yanıtından alınıyor; sunucudaki 30 sn kuralı ve nonce değişmedi | Tekrar koruması sürüyor: imzalanan zaman yine sunucunun saatine yakın, eski sinyal yeniden gönderilemez |

Deneme: `docs/y7a-windows-degerlendirme.md` (senaryo 14 ve 14b).

## K-55 · Deney 3: olay işleme gecikmesi (A6, H3)

Kod `tests/load/` (Python, Locust); nasıl çalıştırılacağı `tests/load/README.md`'de. API'de tek değişiklik Development'taki örnek veri (aşağıda); uç, durum ya da olay eklenmedi.

**Sanal aday gerçek akıştan geçiyor.** Her sanal aday tarayıcıdaki adayla aynı uçları kullanıyor: giriş → oturum → oturum rızası → ajansız devam → yüz doğrulama → kare, ses ve 10 sn'de bir oturum yoklaması → teslim. Durum geçişleri yine `TransitionTo` ile, API'de deneye özel kısayol yok. Ajan kurulmadığı için ajansız devam ediliyor (gerekçe "Deney 3 sanal adayı"); oturumda `NoAgent` işareti olması gecikmeyi etkilemiyor, ajan sinyali yükü ölçüme girmiyor.

| Karar | Gerekçe |
|---|---|
| Sanal adaylar `Seed:LoadTestCandidates` ile, yalnızca Development'ta (`deney01…deneyNN@aiguard.local`, şifre `Seed:DefaultPassword`, en fazla 100). Örnek veri yüklü olsa da eksikler ekleniyor; sınava atanmıyorlar | Davetle açılan hesabın şifresi yalnızca e-postadaki bağlantıyla belirleniyor; 50 hesap için K-06'daki yol. Production'da çalışmıyor |
| Biyometrik rızayı her sanal aday kendisi veriyor, kayıt fotoğrafını yönetici yüklüyor (K-54); fotoğraf adayın videosunun ilk 10 sn'sinden, tek ve net yüzün bulunduğu ilk kare | Gerçek akış; ayrı fotoğraf dosyası gerekmiyor |
| Her koşu yeni sınav (süre 15 dk, saklama 1 gün) | Adayın bir sınavda tek oturum hakkı var. Saklama 1 gün: deneyin kanıt kareleri ve olayları analizden sonra günlük görevle silinsin (K-32) |
| Kare ve ses tarayıcıdaki biçimde: en fazla 640 px, JPEG 0,8; 1 sn'lik, tek başına çözülebilen WebM/Opus parçası | `mediaCapture.ts` ve `mediaMonitor.ts` ile aynı; ses parçası tarayıcıdaki gibi öncekini beklemeden, kare ise önceki yanıtlanmadan gönderilmiyor (o tik atlanıyor, K-45) |
| Videolar ekibin kendi çektiği 10 kısa video: D3'ün kayıt aracıyla senaryolu oturum, ayrı bir klasörde. D3 gönüllü videoları kullanılmıyor (hocanın onayı, 1 Aralık) | D3 rıza metni (`docs/deney2/aydinlatma-ve-riza-v1.md`) amacı olay tespitinin doğruluğuyla sınırlıyor ve yüz şablonu çıkarılmayacağını söylüyor; Deney 3 kayıt fotoğrafından yüz vektörü çıkarıyor. Betik klasördeki bütün videoları aldığı için ekip videoları D3 videolarıyla karışmasın |
| Videolar Locust makinesinde belleğe alınıyor, kare ve ses diske yazılmıyor; 50 aday 10 videoyu paylaşıyor, aynı videoyu kullananlar 30 sn kaymayla başlıyor | Videodan türetilen görüntü videonun dışına çıkmasın. Aynı anda aynı kare gönderilmesin |
| Bütün adaylar doğrulamayı geçince ölçüm aynı anda başlıyor (5 dk); hazırlık ve doğrulama ölçüme girmiyor | H3 sınav sırasındaki olay işlemeyi soruyor; 50 adayın aynı anda doğrulanması ayrı bir yük |
| 60 koşu sabit tohumla karışık sırada (`kosu.py`, `plan.csv`), koşular arasında 30 sn | Isınma ya da gün içi ağ yükü bir koşulu sistematik etkilemesin; yarıda kalırsa kaldığı yerden sürüyor |
| Bütün koşullarda `VISION_WORKERS=4`, `VISION_ORT_THREADS=1` | K-28'deki öneri 50 aday için 4 işçi; koşullar arasında yalnızca aday sayısı ve kare hızı değişsin, yapılandırma değişmesin |
| Sunucudaki Docker `.wslconfig` ile 8 çekirdek ve 12 GB'a sınırlanıyor (ölçüm hazırlığı, 16 Aralık) | Yağmur'un bilgisayarı 14 çekirdek / 20 iş parçacığı; kartın test donanımı 8 çekirdek, 16 GB. Bellek 16 GB'ın tamamı verilirse Windows'a yer kalmıyor; raporda ortam bu değerlerle yazılıyor |
| Ölçüm ve analiz bitene kadar saklama görevi kapalı (`Retention__Enabled=false`, compose'dan api'ye geçiyor; varsayılan `true`) | Saklama 1 gün; 60 koşu güne yayılırsa ya da analiz ertesi gün yapılırsa ilk koşuların olayları silinirdi. Analizden sonra açılınca deney verisi yine silinir |
| Sunucu NTP sunucusu olarak açılıyor (W32Time `NtpServer`, UDP 123 yalnızca Özel ağ ve yerel alt ağ) | `w32tm /stripchart /computer:SUNUCU` sunucuya NTP sorusu gönderiyor; Windows varsayılan olarak yanıt vermiyor, saat farkı ölçülemezdi |
| Ölçüm 7 videoyla (P92, P93, P95–P99), plan 10. P90 (netlik 9–13), P91 (2–9) ve P94 (ilk 29 sn'de eşiği geçen 3 kare) doğrulama eşiğinin (20) altında; ölçümden çıkarıldı, ekibin şifreli kasasında ayrı klasörde (17 Aralık) | Eşik düşürülmedi: sanal aday gerçek akıştan geçiyor, eşik ürünün eşiği. Yeniden çekim ölçümü geciktirirdi; 50 aday 7 videoyu 30 sn kaymayla paylaşıyor |
| Analizde saat farkı her koşu için verisinden kestiriliyor (`analiz.py --saat-farki-kosu`): ölçülen farkın ±250 ms çevresinde, olayların en çoğunun kendi isteğinin gönderim–yanıt aralığına düştüğü bandın ortası. Ölçülen fark (`w32tm`) arama merkezi ve sağlama | Windows saati eşitlemeler arasında kayıyor: ölçüm gecesi fark 145 → 55 → 100 ms oynadı. Önce/sonra ortalamasıyla (119,7 ms) olayların %13'ü (10 adayda %44–48) eşleşmedi; eşleşmeyenler en hızlı olaylardı, ortalama yanlı çıkıyordu. Koşu başına kestirimle 10 680 / 10 680 olay eşleşti (kestirimin kendi ölçütü; bağımsız sağlama ilk ve son koşunun `w32tm` ölçümleriyle uyumu: 144,5 / 136 ve 94,8 / 100 ms), belirsizlik medyan ±12 ms (`docs/deney3/README.md`) |

**Sonuçlar:** `docs/deney3/README.md` (tablolar, grafikler, Kruskal–Wallis). Özetle:

- Ortalama gecikme 10 adayda ~65 ms, 25 adayda 90–108 ms, 50 adayda 272 (1 kare/sn) ve 479 ms (2 kare/sn); p95 147 ms'den 1 090 ms'ye.
- Aday sayısının etkisi iki kare hızında da anlamlı. Kare hızının etkisi 10 adayda yok, 50 adayda var.
- 50 aday / 2 kare/sn'de kareler planlananın ancak %67'si kadar gönderilebildi. Darboğaz vision'ın 4 işçisi (~4 çekirdek); Docker'a verilen 8 çekirdeğin yarısı boştaydı.

**Gecikme tanımı** (kart): olay koşulunu tamamlayan karenin gönderim anı → `events.received_at`. Kamera ve ses bölümü, koşulu bitiren kare ya da ses parçası işlenirken aynı istekte yazılıyor (K-45, K-52). Bu yüzden yalnızca `closedBy = condition` (boşluklarda `recovered`) olaylar ölçülüyor; temizlik turu (`stale`) ve teslim (`sessionEnd`) kareye bağlı değil. Olay, aynı oturumun gönderim–yanıt aralığı kayıt anını içeren isteğiyle eşleştiriliyor. Kayıt anı sunucu, gönderim anı Locust saatiyle; iki bilgisayar NTP ile eşitlenip fark (`w32tm /stripchart`) analize veriliyor, analiz her koşunun farkını bu değerin çevresinde verisinden kestiriyor (yukarıdaki tablo). Saatten bağımsız üst sınır olarak eşleşen isteğin yanıt süresi de raporlanıyor. `received_at` olay satırı kurulurken alınıyor, işlem birkaç ms sonra kapanıyor; fark ihmal edildi.

**İşlenemeyen kare oranı** = (tik − 202 alan kare + vision'ın analiz edemediği kare) / tik. Tik: aday hiç beklemeseydi gönderilecek kare sayısı. Analiz edilemeyen kare kamera kaynaklı `MONITORING_GAP`'lerin `failedFrames` toplamı. Reddedilen (429, 409, 5xx, zaman aşımı) ve atlanan kare ayrı sütunlarda.

**İşlemci ve bellek** sunucuda `kaynak_izle.py` ile 2 sn'de bir: Docker'da `docker stats`, Docker'sız psutil (api, vision, postgres ve sistem).

**İstatistik.** Kruskal–Wallis (`scipy.stats.kruskal`), gözlem birimi koşu (her koşunun ortalama ve p95 gecikmesi): tek tek olaylar bağımsız değil (aynı koşu, aynı sunucu yükü). Her kare hızında aday sayıları, her aday sayısında kare hızları ve altı koşulun hepsi karşılaştırılıyor. H3'ün eşiği burada yazılmadı; GAB'daki hipotezle karşılaştırma raporda (A7).

**Sınırlılıklar.** Ajan sinyali, tarayıcı olayları ve cevap gönderimi yükte yok (sanal aday yalnızca kare, ses ve yoklama gönderiyor). Ses WebM/Opus; Safari gibi WAV'a düşen tarayıcılar ayrıca ölçülmedi (`--ses-bicimi wav` var). Saat farkının ölçüm hatası eşleşmeyi bozabilir; eşleşmeyen olay sayısı her koşuda yazılıyor. Koşu başına kestirim farkın 5 dk boyunca sabit olduğunu varsayıyor; mutlak gecikmede ±10–20 ms belirsizlik kalıyor. Ölçüm ev Wi-Fi'ında yapıldı; ağ gecikmesi ölçülen gecikmenin içinde. Locust tek süreçte çalışıyor (50 adayda yeterli; "hepsi hazır" eşiği süreç içinde).

---

## K-56 · Deney 2 kayıt aracı, senaryo çizelgesi ve etiket biçimi (D3)

Deney 2 için gönüllü kayıtlarının nasıl yapılacağı. Kod: `vision/deney2/` (`record_session.py`, `check_recording.py`, `scenario.py`, `senaryo_A.csv`, `senaryo_B.csv`). Belgeler: `docs/deney2/` (aydınlatma ve rıza metni v1, kayıt protokolü, etiketleme yönergesi). Danışmanla güncellenen kararlar kartın yerine geçiyor: etik kurul yok, ekranda KVKK aydınlatma metni ve açık rıza; en az 50 gönüllü; 7 dk senaryolu + 5 dk temiz oturum; kayıtlar ekip üyelerine dağıtılıyor.

| Karar | Gerekçe |
|---|---|
| Kamera ve mikrofon tek FFmpeg girdisi olarak PyAV ile açılıyor (Windows `dshow`, macOS `avfoundation`); ek kurulum yok (`av==18.1.1` vision'da zaten var, K-51), ekran tkinter | İki akış aynı aygıt saatiyle damgalanıyor. OpenCV ses yakalayamıyor; ayrı bir ses kütüphanesi (sounddevice/PortAudio) ikinci bir saat ve kayma getirirdi; ffmpeg CLI ayrı kurulum isterdi. cv2.putText Türkçe karakter çizemiyor |
| MKV; video H.264 (libx264 veryfast, CRF 20; yoksa MPEG-4), ses aygıtın verdiği gibi PCM; damgalar `pts − t0` ile korunuyor (değişken kare hızı dahil); ses örnek sayısından yeniden damgalanmıyor | MKV yarıda kesilse de açılır, MP4 açılmaz. PCM kayıpsız ve kodlayıcı gecikmesi yok. Aygıt damgası kullanıldığı için ses saati kaysa da görüntüyle hizalı kalır |
| Yönerge zamanları medya zamanına "en küçük (varış − damga)" farkıyla çevriliyor; kayıt, medya zamanı planlanan süreye ulaşınca bitiyor | Tahmin en fazla kamera gecikmesi kadar (~0,1–0,3 sn) erken; ±2 sn'nin çok altında. Ekranın kapanışı dosyaya girmiyor (ilk denemede 1,5 sn ekliyordu) |
| Senaryo: 6 olay × 2; `GAZE_AWAY` 10 sn, diğerleri 8 sn; ilk olay 30. sn, aralar 24 sn (kural ≥ 20), son temiz süre 26 sn, toplam 420 sn. B, A'nın ters sırası; tek kimlik A, çift kimlik B (araç zorunlu tutuyor) | `GAZE_AWAY` art arda 5 ölçüm istiyor; 8 sn'de tepki gecikmesi ve tekil yüz kayıplarıyla pay 1–2 ölçüme iniyordu. 20 sn'lik ara, PHONE'un ≤ 3 sn'lik kapanış gecikmesi ile ±2 sn toleransın toplamından büyük. Ters sırayla her türün ortalama konumu eşit |
| Bakışın bir tekrarı yana ~45° (yaw eşiği 30°), biri aşağı (pitch eşiği 20°); konuşma ve fısıltıda ekrandaki sınav içerikli bir cümle okunuyor | İki eşik de ölçülüyor; 90°'lik dönüş `FACE_MISSING`'e kayıyordu (K-28). Okuma, konuşmayı kesintisiz ve gönüllüler arasında tutarlı yapıyor (art arda 2 parça kuralı, K-52) |
| Çizelgeler kurallardan üretiliyor (`python -m deney2.scenario`); testler kuralları ve repodaki CSV'nin üretilenle aynı olduğunu doğruluyor | Elle düzenlenen bir CSV kuralları sessizce bozabilirdi |
| `SPEECH_WHISPER` yalnızca senaryo ve etiket adı; sistemde olay türü değil (K-05'e eklenmedi) | SPEECH'in fısıltıyı yakalama oranı ayrı raporlanacak (D7) |
| Gönüllü kimliği P01–P99 (ad kabul edilmiyor); `session_id` = `P07_senaryolu_A` / `P08_temiz`; dosyalar `<session_id>.mkv`, `_zaman.csv`, `_meta.json`, etiketler `_etiket.csv`; kimlik aralıkları operatör başına ayrı | KVKK; ad ile kodu eşleştiren liste ayrı şifreli kapta. Dağıtık kayıtta kodlar çakışmıyor |
| Etiket biçimi (E7, D7): `session_id,event_type,start_sec,end_sec`, saniye videonun başından. Aracın `_zaman.csv`'si aynı biçimde ama yönergelerin gösterim anlarını tutuyor (taslak); yer gerçeği videodan etiketleme | Gönüllünün tepkisi yönergeden ~1 sn sonra geliyor (deneme kaydında el çırpma 0,8–1,2 sn sonra) |
| Rıza: kamera açılmadan önce tam ekranda metin ve üç onay kutusu (okudum, açık rıza, 18 yaşını doldurdum); üçü işaretlenmeden onay verilemiyor; onay yoksa ne kayıt ne dosya var; meta'ya sürüm, metnin sha256'sı, UTC onay zamanı ve yaş beyanı yazılıyor, ad yazılmıyor; her oturumda ayrı. Deneme oturumu (P00, 30 sn) rızasız, yalnızca operatörün aygıt kontrolü | Gösterilen metin sonradan değişse de hangisinin onaylandığı ispatlanabiliyor. 18 yaşından küçük gönüllü alınmıyor |
| `--out` zorunlu, var olan bir klasör olmalı ve repo dışında olmalı; aynı adlı dosyanın üzerine yazılmıyor. Otomatik şifreleme ve bulut yükleme yok; şifreli disk (VeraCrypt) protokolde | Kart kapsamı. Windows 11 Home'da BitLocker yok; VeraCrypt Windows ve macOS'ta aynı |
| `deney2/` vision imajına girmiyor (`.dockerignore`); testleri CI'daki vision işinde çalışıyor | Servisin parçası değil |

**Senkron doğrulaması (`check_recording.py`).**
- Yapısal kontroller: iki akışın başlangıç ve bitiş farkı ≤ 0,2 sn; ardışık ses çerçeveleri arasındaki en büyük boşluk ≤ 0,1 sn; ortalama 28–31 fps; düşen kare ≤ %1.
- Alkış kontrolü: yalnızca tek ve ayrık alkışlar kullanılıyor, art arda alkış kümeleri kullanılmıyor (hangi darbenin hangi kareye denk geldiği belirsiz). Her alkış için ±0,5 sn içinde hareketin en büyük olduğu kare aranıyor; ölçüt her alkışta |ses − görüntü| ≤ 0,2 sn.
- Planda bu ölçüt 0,1 sn'ydi. Deneme kaydında aynı akıştaki iki alkış +2 ve +124 ms verdi; ses akışı 30 sn boyunca sabit olduğundan aradaki fark senkron kayması değil, hareket tepesinin temas anını ancak ±3–4 kare doğrulukla bulması. Ölçüt kaba kaymaları yakalıyor; senkronun asıl güvencesi yapısal kontroller.

**Deneme kaydı** (1 Aralık 2026; Windows 11, i5-12450H, "USB webcam" ve yerleşik Realtek mikrofon; 30 sn; kayıt silindi):
- Video: 640×480 H.264 (kamera MJPEG veriyor), 898 kare, 30,06 fps, düşen kare yok (en uzun aralık 48 ms).
- Ses: 44,1 kHz 2 kanal PCM; en büyük boşluk 16 ms (yalnızca başta), toplam +18 ms.
- Senkron: görüntü sesten 78 ms sonra başlıyor; süre 30,0 sn; alkışlar +2 ve +124 ms.
- Boyut: 30 sn'de 18 MB, yani gönüllü başına ~450 MB, 50 gönüllüde ~22 GB.
- İlk denemede art arda alkış yapılmıştı; alkış kontrolü bundan sonra tek alkışa göre yeniden yazıldı ve yönerge "TEK BİR KEZ" oldu.

**D7'ye notlar.**
1. Eşleştirme aralık örtüşmesiyle: etiket iki yana 2 sn genişletilir; sistem olayının aralığı bununla örtüşüyorsa eşleşme. Yalnızca başlangıç anı karşılaştırılırsa PHONE (3 sn'lik kontrol aralığı) kaçırılmış sayılır.
2. Aynı etiketle örtüşen birden fazla SPEECH bölümü yanlış alarm değildir.
3. Etiket ile taslak arasında 2 sn'den büyük fark varsa etiket yeniden kontrol edilir.
4. Videolar sisteme yalnızca `face`, `pose`, `phone` görevleriyle gönderilir; `identity` yok.
5. Temiz oturumlar da etiketlenir; etiketli gerçek olay yanlış alarm sayılmaz.
6. Deney 1 (D6) saldırı videoları ayrı onay ve ayrı seansla çekilir; bu kararın kapsamı dışında.

**Sınırlılıklar.**
- macOS yolu (avfoundation, Tk) Deney 2 kayıtlarında kullanıldı. Linux desteklenmiyor.
- Windows'ta ASCII dışı aygıt adlarında FFmpeg'in alternatif adı kullanılıyor.
- Yönerge zamanı gösterim anıdır; gönüllünün tepki süresini etiket ölçer.
- PyAV wheel'indeki FFmpeg LGPL-3.0+ bildiriyor ama libx264 ile derlenmiş; x264 GPL-2.0+. Araç dağıtılmadığı, yalnızca ekip içinde çalıştığı için sorun değil; servis libx264 kullanmıyor.

## K-57 · Deney 2 ikinci etiketleme ve etiketleyenler arası uyum (E7)

Kart E7: Deney 2 kayıtlarının ikinci etiketlemesi. Kod: `vision/deney2/compare_labels.py`, testler `vision/tests/test_deney2_compare.py`. Yönerge: `docs/deney2/etiketleme-yonergesi.md`, "İkinci etiketleme" bölümü. Etiket biçimi K-56'daki gibi.

| Karar | Gerekçe |
|---|---|
| İki etiketleyen bağımsız dosya yazar: `<session_id>_etiket_1.csv`, `_etiket_2.csv`; dosya adında kişi adı yok. İkinci etiketleyen birincinin dosyasını açmaz | Aynı adla iki dosya birbirinin üzerine yazılırdı. Birinciyi gören ikinci etiketleyen ondan etkilenir, uyum yapay olarak yükselir |
| Eşleştirme D7'nin kuralıyla: aynı tür, biri iki yana 2 sn genişletilince örtüşme; birebir, önce başlangıç ve bitiş farkı en küçük çift. Türler arası eşleşme yok (`SPEECH` ile `SPEECH_WHISPER` anlaşmazlık) | Yer gerçeğinin güvenilirliği, D7'nin sistemi ölçtüğü ölçekte ölçülmeli. Fısıltı ayrı raporlandığı için türün kendisi de uyuşmalı |
| Eşleşen çiftte başlangıç ya da bitiş farkı 2 sn'den büyükse "sınır farkı" olarak listelenir | Örtüşen ama sınırı çok farklı etiket (ör. bakışın bitişi) D7'de farklı sonuç verebilir |
| Ölçüler: olay türü başına pozitif uyum (2 × eşleşen / toplam olay) ve 1 sn'lik dilimlerde Cohen kappa (kart E7; scikit-learn `cohen_kappa_score` ile aynı formül, testte karşılaştırılıyor); oturum süresi `session_id`'den (senaryolu 420, temiz 300 sn) | Olay tespitinde "olay yok" sayılamadığı için olay düzeyinde kappa tanımsız; pozitif uyum F1'le aynı formül. Zaman kappası sınır örtüşmesini de yansıtır. scikit-learn vision imajını büyütmesin diye formül elle yazıldı |
| Araç son etiketi yazmaz; anlaşmazlık videodan birlikte izlenerek çözülür, sonuç `_etiket.csv`. Rapordaki uyum uzlaşmadan önceki dosyalarla | Hangisinin doğru olduğunu yalnızca video söyler. Uzlaşmadan sonraki dosyalarla uyum her zaman 1 olurdu |
| Araç yalnızca okur ve ekrana yazar; dosya üretmez. Yalnızca standart kütüphane | Etiketler şifreli kapta kalır; operatör bilgisayarında ek kurulum gerekmez |
| Dosya doğrulaması: başlık, oturum adı (dosya adıyla aynı), altı tür, sayısal zaman, 0 ≤ başlangıç < bitiş ≤ oturum süresi, sıralı satırlar; noktalı virgül görülürse Türkçe Excel uyarısı | Yönergedeki kurallar; en olası hata Türkçe bölge ayarlı Excel |
| Bir türde uyum 0,80'in altındaysa tanım ekipçe yeniden okunur, netleşirse yönergeye yazılır ve o türün etiketleri gözden geçirilir | Düşük uyum genelde tanımın belirsizliğinden gelir; ölçüt sabit, D7'den önce |

Kapsam (kart E7): Dilan'ın seçtiği oturumların %30'u; birinci etiketleyen Dilan, ikinci Esma.

**K-59 ile güncellendi:** birinci etiketleyen kayıtçı, ikinci etiketleme çapraz; ayrıntı K-59.

## K-58 · Deney 1 canlılık değerlendirmesi: CelebA-Spoof (D6)

Kart D6, H1 (Öneri Formu 1.1). Kod: `vision/deney1/` (`score_images.py`, `report.py`, `metrics.py`, `celeba_spoof.py`, `celeba_zip.py`), testler `vision/tests/test_deney1_*.py`. Ayrıntılar ve indirme planı: `docs/deney1/README.md`. Ek paketler `vision/requirements-deney.txt` (scipy, statsmodels); servise ve imaja girmiyor.

| Karar | Gerekçe |
|---|---|
| Değerlendirme servisin fonksiyonlarıyla, aynı süreçte ve `face_service.verify` ile aynı sırada: kare sınırı (base64 1 398 104 karakteri aşarsa `VALIDATION_ERROR`), `decode_bytes`, MediaPipe, tek yüzde iki MiniFASNet. Uç kullanılmıyor. Eşdeğerlik testi: sahte modellerle `verify` ve uçla aynı durum, skor ve karar; `models` işaretli test gerçek modellerle | Uç 3–5 kare ve referans vektörü istiyor, sınıf olasılıklarını döndürmüyor (K-29'daki argmax karşılaştırması için gerekli). Ayrı yazılmış bir hat, ölçülenin sistemin kendisi olduğunu garanti etmezdi |
| Eşik `config.yaml`'dan (0,5) okunur ve CSV'nin her satırına yazılır; bu kart eşiği değiştirmez | H1 varsayılan eşikte ölçülüyor (K-29) |
| Yakalanamayan görüntüler (`VALIDATION_ERROR`, `INVALID_IMAGE`, `NO_FACE`, `MULTIPLE_FACES`) iki biçimde sayılır. ISO tarzı (birincil): APCER ve BPCER yalnızca `OK` görüntülerde, FTA ayrı tabloda. Sistem düzeyi (ikincil): hepsi "geçmedi", saldırıda doğru ret, canlıda hatalı ret | Sınıflandırıcının hatası yüz bulucununkinden ayrı görünsün; adayın gerçekte yaşadığı sonuç da raporda kalsın |
| Kartın üç saldırı grubu: basılı (Photo, Poster, A4), telefon (Phone), dizüstü (PC). APCER_max yalnızca bunlar üzerinden; Pad ve maskeler ayrı satırda. ACER = (APCER_max + BPCER) / 2; gruplardan biri boşsa tanımsız | Kartın saldırı türleri. Eksik bir grupla en büyük APCER olduğundan küçük görünürdü |
| Oranlar için %95 Wilson (`proportion_confint`, `method="wilson"`); ACER'e aralık verilmez | Kart; ACER bir oran değil |
| Işık: kartın üç grubundaki saldırılar birlikte, `Normal`–`Dark` 2×2 `chi2_contingency` (Yates açık); beklenen değer 5'in altındaysa karar `fisher_exact` ile. İkincil: saldırısı olan bütün ışık düzeyleri. α = 0,05 | Kart. CelebA-Spoof'ta canlıların ışık etiketi büyük olasılıkla yok; o durumda BPCER tüm canlılardan |
| H1 iki kısımlı: (1) normal ışıkta ACER < 0,10; (2) birincil test anlamlı **ve** hata düşük ışıkta daha yüksek. İkisi sağlanırsa "doğrulandı", biri sağlanmazsa "doğrulanmadı", veri yoksa "değerlendirilemedi". ISO tarzı ve sistem düzeyi ayrı yazılır | Test iki yönlü, hipotez yönlü ("artar") |
| CelebA-Spoof yalnızca resmî kaynaktan (GitHub README'deki Drive/Baidu) ve repo dışında (`--root`) kullanılır. Skor CSV'si de repo dışında; betik repo içine ve var olan dosyanın üzerine yazmayı reddeder. Repoya yalnızca toplu tablo girer | Lisans yalnızca ticari olmayan araştırmaya izin veriyor; veri seti ve türetilen veri dağıtılamaz. Üçüncü taraf kopyaların kaynağı belirsiz |
| Kaynak veri seti ile ekip kayıtlarının sonuçları ayrı raporlanır | Kart |

**Doğrulananlar (veriyle):** Drive'daki dosya listesi ve boyutları; ışık kodlarının sayısal karşılığı; canlılarda ışık etiketi yok. **Açık kalanlar:** ortam kodlarının karşılığı; "PC = dizüstü" eşlemesi; ISO/IEC 30107-3'ün ACER hakkındaki ifadesi. Sonuç: `docs/deney1/sonuc-celeba-spoof.md` (H1 doğrulanmadı).

**Gelecek çalışma (yapılmadı; ekip üyelerinin kendi kayıtları, Deney 1 için ayrı rıza metniyle):** ekip saldırı kayıtları. Koşullar: basılı fotoğraf, telefon ekranında fotoğraf, dizüstü ekranında video; normal ve düşük ışık. Karar video düzeyinde: K-29 kuralı videodan örneklenen karelere uygulanır. Deneme sayıları kayıttan önce sabitlenir. Deney 1 için ayrı rıza metni hazırlanır; K-56'daki altyapı kullanılır, ayrı onay ve ayrı seansla. Kod: `record_attack.py`, `score_videos.py`.

**Sınırlılık:** Silent-Face orijinalde başka bir yüz bulucunun kutusuyla eğitildi, servis ise MediaPipe kutusunu kullanıyor (K-28). Ölçülen, sistemin gerçek davranışı; kutu farkının etkisi ayrıca ölçülmüyor.

## K-59 · Deney 2 paylaşılan etiketleme ve etiketleme aracı (D7, E7)

Ekip kararı (5 Aralık 2026): final haftası nedeniyle Deney 2 etiketlemesi kayıtçılar arasında paylaşılıyor. K-57'nin kapsam satırının yerine geçer; K-57'nin diğer kararları (dosya adları, bağımsızlık, eşleştirme, ölçüler, uzlaşma) geçerli. Yönerge: `docs/deney2/etiketleme-yonergesi.md`. Araç: `vision/deney2/label_session.py`, testler `vision/tests/test_deney2_label.py`.

| Karar | Gerekçe |
|---|---|
| Birinci etiketleyen oturumu kaydeden kişi (kayıtçı): dört kayıtçı (Dilan, Ayşe, Esma, Şeyma; kimlik aralıkları kayıt protokolünde), kişi başı ~25 oturum, `_etiket_1.csv`. Etiket videodan çıkarılır; `_zaman.csv` yalnızca olayı bulmak için, zamanları kopyalanmaz | 100 oturumu final haftasında tek kişi etiketleyemez. Kayıtçı oturumda bulunduğu için yanlış yapılan yönergeleri biliyor; yer gerçeği yine videodan (K-56) |
| Başlamadan önce ayar oturumu: dört kayıtçı, ayar için kaydedilen ilk senaryolu ve ilk temiz oturumu (varsayılan `P01_senaryolu_A` ve `P01_temiz`) bağımsız etiketler (`ayar\K1`…`ayar\K4`); her çift `compare_labels` ile karşılaştırılır, farklı yorumlanan yerler konuşulup yönergeye yazılır. Ayar dosyaları uyum ölçüsüne girmez; ayar oturumları ikinci etiketleme seçimine alınmaz | Dört kişinin tanımı farklı okuması sistematik hataya dönüşür; ayar bunu ölçümden önce yakalar. Konuşulan oturum artık bağımsız etiketlenemez |
| İkinci etiketleme: ayar oturumları dışındaki oturumların %30'u; senaryolu ve temiz ayrı ayrı ⌈0,30 × n⌉, sabit tohumla rastgele (`random.Random(491).sample`, sıralı `session_id` listesinden). İkinci etiketleyen o oturumu kaydeden kişi olamaz: Esma'nın kaydettikleri Dilan'a, diğerleri Esma'ya | Orantılı seçim uyumu oturum türüne göre yanlı yapmaz; sabit tohumla seçim yeniden üretilebilir |
| Etiketler ve notlar videolarla aynı şifreli kasada Dilan'a elden teslim edilir; D7 analizi ve uzlaşmanın takibi Dilan'da. İkinci etiketlemeye giden oturumların yalnızca `.mkv` ve `_zaman.csv`'si ayrı bir şifreli kapla verilir, `_etiket_1.csv` ve notlar verilmez | Tek kopya, tek analiz yeri; bağımsızlık (K-57) |
| Kim hangi oturumu etiketledi dosya adına girmez; kasada `etiketleyenler.csv` (`session_id,kayitci,etiketleyen_1,etiketleyen_2`), ayar kodları `ayar\kodlar.txt`. Notlar etiketleyen başına ayrı: `<session_id>_etiket_1_notlar.txt`, `_etiket_2_notlar.txt` | K-57: dosya adında kişi adı yok; raporda etiketleyen dağılımı yine yazılabilir. Ortak notlar dosyası ikinci etiketleyene birincinin notlarını gösterirdi |
| Etiketleme aracı PyAV (görüntü ve ses çözme), numpy ve tkinter ile; ses `sounddevice` ile çalınıyor. `sounddevice` mediapipe'ın bağımlılığı olarak `requirements.txt` ile zaten kuruluyor; Windows ve macOS wheel'leri PortAudio'yu içeriyor, ayrı paket dosyası gerekmedi. Ses çalınamazsa araç sessiz açılır, enerji şeridi yine gösterilir | Ek kurulum yok. Kayıt aracı ikinci saat kaymasın diye sounddevice kullanmıyor (K-56); burada saat oynatmanın kendisi, kayma sorunu yok |
| Doğru kare: açılışta video paketlerinden kare zamanları ve anahtar kareler çıkarılır; atlamada önceki anahtar kareye gidilip hedef kareye kadar çözülür. Zaman → kare "zamanı ≤ t olan son kare". Oynatmada saat sesin örnek sayacı; enerji şeridi 20 ms'lik RMS, dBFS | H.264 yalnızca anahtar karede çözülmeye başlar; kayıt değişken kare hızlı olduğu için fps × t kayar (K-56). dB ölçeğinde fısıltı da görünür |
| Kaydetme `compare_labels.read_labels` ile doğrulanır (kopya kural yok): geçici dosyaya yazılır, doğrulanırsa yerine konur. Var olan etiket dosyası açılışta okunup düzenlemeye açılır; geçersizse araç açılmaz. `--out` verilmezse videonun klasörü; repo içi reddedilir (`record_session.validate_output_dir`). Taslağın zamanını etikete aktaran bir komut yok | Tek doğrulama kuralı; yarıda kesilen kayıt yarım dosya bırakmaz. Ayar oturumunda dört dosya aynı adı taşıdığı için ayrı klasör gerekiyor |

**Gerçekleşen:** 46 gönüllü (hedef 50); ikinci etiketleme 20 oturum (%22, hedef %30).

## K-60 · Güvenlik testleri ve OWASP Top 10 düzeltmeleri (Y6)

Y6'da OWASP Top 10 (2021) kategorileri kodda tek tek incelendi; bağımlılıklar (NuGet, npm, PyPI), git geçmişi (gitleaks) ve çalışan sistem (OWASP ZAP, web pasif ve API aktif tarama) tarandı. Bulgu ve düzeltmelerin tamamı `docs/y6-guvenlik-testleri.md`'de.

| Karar | Gerekçe |
|---|---|
| Girişsiz kimlik doğrulama uçlarına IP başına hız sınırı: giriş, yenileme, davet, sıfırlama ve şifre değiştirme dakikada 30; "şifremi unuttum" dakikada 5 (`RateLimiting` ayarı, `RateLimitingSetup`). Aşılınca 429, `Retry-After` ve günlükte uyarı | Hesap kilidi tek hesaba karşı denemeyi durduruyor ama aynı şifreyi çok hesapta denemeyi (password spraying) ve bir adayın hesabını bilerek kilitletmeyi durdurmuyor (A04, A07). Sınav salonunda adaylar aynı dış IP'den gelebileceği için sınır geniş ve ayarlanabilir; IP güvenilen vekilden (K-16) |
| Ajanın sinyal ve eşleşme uçları sınırlanmıyor | Sinyal HMAC'li, her aday 5 sn'de bir gönderiyor; aynı IP'deki salonda sınır meşru sinyalleri düşürürdü. Eşleşme kodu 256 bit, tahmin edilemiyor (K-19) |
| SMTP ayarlı değilken davet ve sıfırlama bağlantısı yalnızca Development'ta günlüğe yazılıyor; başka ortamda yalnızca "gönderilemedi" uyarısı | Bağlantıdaki belirteç bir kimlik bilgisi; günlüğü okuyan başkasının şifresini belirleyebilirdi (A09, A02) |
| Kestrel'in istek hataları (`BadHttpRequestException`, ör. gövde sınırı) kendi durum koduyla dönüyor (413), 500 değil | ZAP aktif taraması uzun gövdede 500 gördü ("Buffer Overflow" uyarısı). Taşma yok; sınır doğru reddediyordu ama yanıt sunucu hatası görünüyor ve günlüğü hatayla dolduruyordu (A05) |
| API yanıtlarında `X-Content-Type-Options: nosniff` ve `Cross-Origin-Resource-Policy: same-origin`; nginx'te de CORP. COEP eklenmedi | nginx atlansa da tür tahmini ve başka sitenin yanıtı okuması olmasın (A05). COEP yalnızca `SharedArrayBuffer` gibi özellikler için gerekiyor; ajana giden istek ve kamera akışını bozma riski var |
| Docker Compose'da PostgreSQL ve API portları varsayılan olarak yalnızca `127.0.0.1`'e; API için `API_BIND` ile açılabiliyor | Aynı ağdaki biri veritabanına ya da nginx'i atlayarak API'ye doğrudan bağlanamasın; dışarıya tek giriş güvenlik başlıklı nginx (A05). Sanal makine denemesi için açılabilir (Y5, Y7b) |
| CI iş akışının belirteci salt okunur (`permissions: contents: read`) | Kontroller repoya yazmıyor; ele geçirilen bir adım belirteçle repoya yazamasın (A08) |
| Açıklı bağımlılıklar güncellendi: vision `fastapi` 0.165.2 (Starlette 1.10), test projelerinde `System.Net.Http` 4.3.4 ve `System.Text.RegularExpressions` 4.3.1, `SignalR.Client`/`Mvc.Testing` 8.0.34, npm geliştirme araçları; web imajı Node 24 ve nginx 1.30 | A06. Node 20'nin desteği Nisan 2026'da bitti; CI zaten Node 24 kullanıyordu |

Deneme ve rapor: `docs/y6-guvenlik-testleri.md`.

## K-61 · Deney 2 analizi: kayıtların sistemden geçirilmesi ve H2 (D7)

Kart D7, H2 (Öneri Formu 1.1). Kod: `vision/deney2/` (`analyze.py` komut, `measure.py` ölçüm, `replay.py` C# aracının çağrılması, `evaluate.py` eşleştirme ve metrikler, `report.py` tablolar), `api/tools/AIGuard.Deney2Replay` (olay kuralları). Testler `vision/tests/test_deney2_{evaluate,measure,analyze}.py`, `api/tests/AIGuard.UnitTests/Deney2`. Kullanım: `docs/deney2/README.md`, "Analiz (D7)". Ek paketler `requirements-deney.txt` (statsmodels, scipy); .NET 8 SDK.

| Karar | Gerekçe |
|---|---|
| Kayıt tarayıcının gönderdiği biçimde ölçülür: k = 1, 2, … sn'de "zamanı ≤ k olan son kare" JPEG 0,8 (≤ 640 px); [k − 1, k) ses parçası ayrı bir WebM/Opus dosyası (32 kbit/sn), k anında alınmış sayılır. Her k'de önce ses, sonra kare | `mediaMonitor.ts` (saniyede 1 kare, 1 sn'lik parça) ve `mediaCapture.ts` (JPEG 0,8, Opus 32 kbit/sn) ile aynı; analiz sistemin gördüğünü görsün |
| Ölçüm servisin kendi fonksiyonlarıyla, aynı süreçte (`frame_service.analyze`, `audio_service.analyze`); görevler `face`, `pose`, `phone`; `identity` yok. Eşdeğerlik testi: sahte modellerle betik ve uç aynı değerleri veriyor | K-58'deki yöntem. Rıza metni yüz şablonunu yasaklıyor (README D7 notu 7) |
| Olayları API'nin gerçek C# kodu üretir: `AIGuard.Deney2Replay` `CameraMonitor` ve `CameraEpisodeCloser`'ı, önceden hesaplanmış ölçümü döndüren sahte görüntü servisi ve bellekte toplayan depolamayla çalıştırır; şifreleme anahtarı "yok" verildiği için kimlik kontrolü kapalı. Kaydın sonu teslim gibi (`sessionEnd`). Python'da kural yok | Yeniden yazılan kurallar API'den sessizce ayrılabilirdi. `CameraMonitor` yalnızca arayüzlere bağlı; veritabanı, Docker ve gerçek zamanlı oynatma gerekmiyor. Bütün API'yi Docker'da çalıştırmak hem gerçek zamanlı oynatma (~20 saat; sunucu kendi saatini kullanıyor) hem de yüz kaydı (rıza metnine aykırı) isterdi. Proje sln'de; CI derliyor, kurallar değişirse araç da onları kullanır |
| Telefon her karede ölçülür, hangi ölçümün kullanılacağına `CameraMonitor` karar verir (son telefon ölçümünden ≥ 3 sn) | Zamanlama da API'nin kodundan gelsin |
| Python ile C# arasında JSONL ölçüm dosyası (`<session_id>_olcum.jsonl`: başlık, satırlar, `end`); ortak sentetik örnek (`vision/tests/deney2_ornek`) iki dilin testinde de kullanılıyor | Biçim sözleşmesi iki tarafta da sınanıyor |
| Eşleştirme `compare_labels.match_type` ve `overlaps` ile (±2 sn, bire bir); sistem çıktısı `read_labels` ile okunur, tek ölçümlük bölümün süresi 0 olabilir (`allow_zero_length`) | Kopya kural yok; E7'deki uyum ölçüsüyle aynı ölçek |
| Bölünme: aynı etikete denk gelen ek SPEECH bölümü yanlış alarm sayılmaz. Ana sonuçlarda yalnızca SPEECH (README D7 notu 2); bütün türlere uygulanmış hâli duyarlılık tablosunda | Konuşmadaki ≥ 1 sn duraklama bölümü böler; diğer türlerde etki ayrıca görülsün |
| Fısıltı iki aşamalı: sistemin SPEECH olayları önce SPEECH etiketleriyle, artanlar SPEECH_WHISPER etiketleriyle eşleşir, hâlâ artan yanlış alarmdır. Fısıltıyı yakalayan olay yanlış alarm değil ama H2'nin SPEECH recall'una girmez | H2 "normal ses düzeyi" diyor; fısıltıda gerçekten biri konuşuyor |
| Recall, precision ve F1 senaryolu oturumlardan (Wilson %95); saatlik yanlış alarm temiz oturumlardan, payda videonun ölçülen süresi (Poisson kesin %95). Temiz oturumdaki etiketli gerçek olay yanlış alarm değil. H2'de GAZE_AWAY yalnızca ≥ 5 sn süren etiketlerle; karar nokta tahminine göre, aralık yanında | README D7 notu 4; yanlış alarm bir oran değil sayım. H2 "en az 5 saniye süren bakış sapması" diyor |
| Etiket: `_etiket.csv` (uzlaşılmış), yoksa `_etiket_1.csv`; `_etiket_2.csv` olup uzlaşma yapılmamışsa ve etiket yoksa oturum atlanıp listelenir. `--root` yalnızca klasörün kendisi (ayar\\, hatali\\ girmez); aynı oturum iki kez (aynı gönüllünün A ve B kaydı dahil) hata. `--exclude` duyarlılık analizi için | K-57, K-59; ayar kopyaları ve hatalı kayıtlar sonuca karışmasın |
| Ölçüm dosyası önce `.tmp`, bitince yerine; başlıkta eşiklerin ve model dosyalarının sha256'sı, videonun boyutu ve değişme zamanı. Uyuşan dosya yeniden ölçülmez, uyuşmayanın üzerine `--yeniden-olc` olmadan yazılmaz | 50 gönüllüde ilk çalıştırma ~1–1,5 saat; yarıda kesilen ölçüm tamamlanmış görünmesin |
| Ara dosyalar (`_olcum.jsonl`, `_sistem.csv`, `deney2_analiz.md`, `deney2_analiz_oturumlar.csv`) videoların yanında; `--root` repo içindeyse komut çalışmaz. Repoya yalnızca P kodu içermeyen toplu tablo (`docs/deney2/sonuclar.md`); `--md` repo içinde başka yere yazmaz | Kayıttan türetilmiş, oturum kimliği içeren dosyalar şifreli diskte kalır (K-56). Geri çekmede bunlar da silinir (kayıt protokolü 7. bölüm) |
| Eşikler değişmez: `config.yaml` ve `CameraMonitorOptions` varsayılanları | H2 sistemin mevcut ayarlarıyla ölçülüyor |

**Sınırlılıklar.**
- Tarayıcının ses işlemesi (yankı engelleme, gürültü bastırma, otomatik kazanç; `getUserMedia({ audio: true })`) taklit edilmiyor; kayıt aygıttan ham alındı. Fısıltıda gerçek tarayıcı farklı sonuç verebilir.
- Kare çift sıkıştırılıyor (kayıtta H.264, analizde JPEG); tarayıcı canlı görüntüden tek JPEG alıyor.
- Kare anları tam saniyelerde; tarayıcıda gönderimin evresi rastgele. Fark ±2 sn toleransın çok altında.
- Aynı gönüllünün aynı türdeki iki tekrarı bağımsız değil; Wilson aralığı bunu hesaba katmıyor.
- Ağ gecikmesi, sıra dışı gelen ses sonuçları ve vision hataları (MONITORING_GAP) süreç içinde oluşmuyor; bunlar Deney 3'ün (K-55) konusu.

---

## K-62 · Arka uç akış denetimi: yarış, kilit ve kayıt düzeltmeleri

Y6'nın OWASP taramasından (K-60) sonra arka uç, önyüz, nginx/Docker, vision ve ajan kodda tek tek yürütüldü. Arka uç akışları: kimlik doğrulama, kullanıcı yönetimi, biyometrik rıza ve kayıt fotoğrafı, sınav başı doğrulama, sınav oturumu (başlatma, sorular, cevap, teslim), tarayıcı olayları, kamera ve ses, ajan eşleştirme ve sinyal, sınav ve atama yönetimi, inceleme ve raporlar, bildirimler, platform ayarları, reddedilen isteklerin kaydı, saklama süresi. Her aday ucunda sahiplik kontrolü (`IsCandidateOfAsync` ya da servis sorgusunda aday kimliği) ve her yönetim/inceleme ucunda policy (K-32) doğrulandı. Bulunanlar ve düzeltmeler:

| Bulgu | Etki | Düzeltme |
|---|---|---|
| Kayıt fotoğrafı yüklenirken rıza ve oturum durumu görüntü servisi çağrısından **önce** kontrol ediliyordu. Servis birkaç saniye sürerken aday rızasını geri alırsa vektör yine kaydediliyordu; aday bu arada doğrulama adımına geçerse referans değişebiliyordu | Rızası geri alınmış adayın yüz vektörü veritabanında kalıyordu (FR-05, KVKK); referans sınav sırasında değişebiliyordu (K-27) | Kullanıcı satırı kilidi (`IAppDbContext.LockUserAsync`, `SELECT … FOR UPDATE`). Fotoğraf yükleme servis yanıtından sonra kilit altında aday, rıza ve oturum durumunu yeniden kontrol ediyor; rıza verme ve geri alma da aynı kilidi alıyor. Test: servis çalışırken rıza geri alınınca vektör yok; doğrulama adımına geçilince eski referans kalıyor (düzeltme olmadan iki test de kırılıyor) |
| Şifre değiştirmede yanlış mevcut şifrenin sınırı yalnızca IP başına hız sınırıydı (dakikada 30); hesap kilidi işlemiyordu | Ele geçirilmiş bir erişim belirteciyle mevcut şifre denenip hesap devralınabilirdi | Girişle aynı sayaç ve kilit: 5 hatada 15 dk kilit, `user.lockout` kaydı, yenileme belirteçleri iptal; kilitliyken doğru şifre de denenmiyor (429) |
| Şifre değişince bekleyen sıfırlama bağlantısı geçerli kalıyordu | Daha önce istenmiş bir bağlantıyla şifre yeniden belirlenebilirdi | Başarılı şifre değişikliği sıfırlama belirtecini siliyor |
| "Şifremi unuttum" kayıtlı e-postada SMTP gönderimini bekliyordu, kayıtsızda hemen dönüyordu | Yanıt süresinden e-postanın kayıtlı olup olmadığı anlaşılabilirdi (A07) | E-posta arka planda gönderiliyor (gönderici tekil, veritabanı kullanmıyor, hatayı günlüğe yazıyor); yanıt süresi e-postaya bağlı değil |
| Reddedilen her istek (S-27) denetim kaydına yazılıyordu; girişsiz 401'ler de sınırsızdı. Kayıt 1 yıl silinemiyor (K-32) ve yol bilgisi bazı uçlarda birkaç KB olabiliyordu | Kimlik bilgisi olmayan biri ardı ardına istekle silinemeyen tabloyu şişirebilirdi | Girişsiz 401: aynı IP, yöntem ve **uç şablonu** için dakikada bir kayıt; aradaki retler sonraki kayda `suppressed` sayısıyla giriyor, iz kaybolmuyor. Kimlik değiştirerek (farklı guid) atlatılamıyor. Giriş yapmış kullanıcının 403'leri eskisi gibi tek tek. Yol ve şablon en fazla 300 karakter |
| nginx'te `client_max_body_size` yoktu (varsayılan 1 MB); API kayıt fotoğrafını ve sınav başı doğrulama karelerini ~5 MB'a kadar kabul ediyor | Docker'da 1 MB'tan büyük fotoğraf ve doğrulama isteği API'ye ulaşmadan 413 alıyordu; yerelde (Vite) görünmüyordu | `location /api/` için 6 MB. Her ucun asıl sınırı API'de kalıyor |
| `Microsoft.Bcl.Cryptography` 10.0.13 (MailKit → MimeKit → `System.Security.Cryptography.Pkcs` üzerinden) yüksek önem dereceli DoS açığı içeriyor (CVE-2026-128145), Y6'dan sonra yayımlandı | Bağımlılık açığı (A06) | Infrastructure'da düzeltilmiş 10.0.16 doğrudan sabitlendi; MailKit güncellenince kaldırılabilir. npm, PyPI (vision) ve ajan paketleri temiz |
| Şifre değişince ya da sıfırlanınca yenileme belirteçleri iptal ediliyordu ama elde kalan erişim belirteci 15 dakika daha geçerliydi | Şifresi ele geçirilip değiştirilen hesapta saldırganın açık oturumu birkaç dakika sürebiliyordu | Güvenlik damgası (`User.SecurityStamp`, JWT'de `sst`). Her istekte aktiflik ve rolle birlikte karşılaştırılıyor; şifre değişince, sıfırlanınca ve şifre değiştirmede hesap kilitlenince yenileniyor. Önyüz şifre değişince yeniden giriş yaptığı için kullanıcı oturumu düşmüyor. Göç `K62_GuvenlikDamgasi` var olan kullanıcılara rastgele damga veriyor; damgasız eski belirteçler bir sonraki istekte reddedilip yenileme belirteciyle yenileniyor |
| S-23: rıza eşleştirme ya da doğrulama adımında geri alınınca oturum iptal edilemiyordu | Aday takılı kalıyordu: vektör silindiği için doğrulanamıyor, oturum doğrulama adımında olduğu için yeni fotoğraf da yüklenemiyordu | Durum makinesine `AgentPairing → Cancelled` ve `IdentityVerification → Cancelled` eklendi (FR-05; K-24 tablosu güncellendi). Hak sınav başlamadan kullanılmadığı için aday yeniden rıza verip fotoğrafı yüklenince yeni oturum açabiliyor (testli) |

**Kontrol edilip belgeyle uyumlu bulunanlar** (değişiklik yok): önyüzün çağırdığı bütün uçlar ve istek alanları arka uçla birebir aynı; önyüzde HTML enjeksiyonuna açık kod yok, belirteçler sekmeye özel `sessionStorage`'da, girişten sonraki yönlendirme yalnızca uygulama içi adrese, ajana giden istekte JWT yok; nginx CSP ve güvenlik başlıkları, güvenilen vekil (yalnızca nginx'in adresi, tek atlama), Docker'da veritabanı ve API portları yalnızca bu bilgisayara, vision iç ağda; vision servis anahtarı sabit zamanlı karşılaştırma ve görüntü boyutu açmadan önce kontrol; ajan yalnızca loopback'te, Host ve Origin kontrolüyle; yönetim uçlarında alan doğrulamaları (uzunluk, aralık, e-posta, yalnızca https adres, NaN); sınav başı doğrulamada deneme sınırı yok, her başarısız deneme kanıt karesiyle olay (GAB FR-13 ve Senaryo 2 güncel hâliyle "birkaç kez daha dener"); sınav başlamadan gelen tarayıcı ve ajan olayları "Sınav başlamadan önce …" gerekçesiyle kaydediliyor (K-16); bağlantı kesikken cevap kabul edilip "izlenmeyen" işaretleniyor (FR-09, FR-26); atama rolü kullanıcı rolüyle aynı olmak zorunda (K-23); platform ayarlarının okuma ucunda gizli değer yok; toplu rapor tekil raporla aynı erişim kuralını kullanıyor.

**Kabul edilen riskler ve sınırlılıklar**

- SignalR bağlantısı kimliği bağlanırken doğruluyor; şifre değişince açık hub bağlantısı belirtecin süresi dolana kadar (en fazla 15 dk, `CloseOnAuthenticationExpiration`) açık kalıyor. Hub yalnızca aday adı içermeyen "inceleme bekleyen oturum" bildirimi gönderiyor (K-31).
- Oturum kimliğini bilen biri bozuk imzalı ajan sinyaliyle o oturuma `AGENT_SIGNAL_INVALID` yazdırabilir. Kart geçersiz sinyalin de kaydedilmesini istiyor (Y2); oturum kimliği tahmin edilemiyor (K-02) ve risk motoru aynı türün katkısını sınırlıyor (K-17).

---

## Açık konular

| # | Konu | İlgili | Öneri |
|---|---|---|---|
| S-1 | A4'teki not ucu için ayrı tablo mu, `ReviewerDecision.Note` mu? | Ayşe, Şeyma | **Çözüldü (A4):** ayrı `reviewer_notes` tablosu, oturuma birden fazla not; karar notu `ReviewerDecision.Note`'ta (K-31) |
| S-2 | Şifre özetleme yöntemi | Esma | **Karar (E2):** ASP.NET Core Identity PasswordHasher (PBKDF2) kalıyor; değişirse yalnızca `IdentityPasswordHasher` etkilenir |
| S-3 | HMAC anahtarının şifreli saklanması (K-08) | Yağmur | **Çözüldü (Y2, K-21; Y6'da doğrulandı):** anahtar veritabanına hiç yazılmıyor; yalnızca SHA-256 özeti (`SessionKeyHash`) tutuluyor, anahtar API ve ajanın belleğinde. Şifreli saklanacak bir alan kalmadı |
| S-4 | Docker ortamında göçlerin uygulanması (K-07) | Yağmur | **Çözüldü (E1b):** compose'daki tek seferlik `migrate` servisi EF göç paketini (`efbundle`) çalıştırıyor; `api` bunun başarıyla bitmesini bekliyor |
| S-5 | A6, E5b'ye bağlı ama tarihleri çakışıyor | Ayşe, Esma | **Betikler hazır (A6, K-55):** ölçüm E5b'den ve deneme turu düzeltmelerinden (K-54) sonra, Yağmur'un bilgisayarında Docker Compose ile; ekibin çektiği 10 video gerekiyor (D3 gönüllü videoları değil, K-55). **Ölçüldü (17 Aralık):** 60 koşu, 7 videoyla; sonuçlar `docs/deney3/README.md` |
| S-6 | Cevaptaki sorunun oturumun sınavına ait olması veritabanında zorlanmıyor | Esma (E4) | **Çözüldü (E4):** serviste kontrol ve test (K-24) |
| S-7 | Uygulama yerelde `postgres` süper kullanıcısıyla bağlanıyor | Ayşe (A5), Yağmur (E1b) | **Çözüldü (A5, K-50):** `docs/sql/uygulama-kullanicisi.sql` yetkisi kısıtlı `aiguard_app` kullanıcısını açıyor (yalnızca veri okuma/yazma). Docker Compose'da `db-user` adımı açıyor, api bu kullanıcıyla bağlanıyor (GAB 3.3.2) |
| S-8 | `agent_signals` hızlı büyüyor; kullanıcı silme talebi | Ayşe (A5) | **Karar (A5, K-50):** sinyaller saklama süresiyle siliniyor (K-32). Ayrı silme talebi ucu GAB'da yok, eklenmedi; talep yaşam döngüsüyle ve rızanın geri alınmasıyla karşılanıyor. Ekip isterse kart açılmalı |
| S-9 | Olay ucu E2 gelene kadar yalnızca Development'ta açıktı | Esma (E2), Ayşe | **Çözüldü (E2):** aday rolü ve oturum sahipliği kontrolü (K-20) |
| S-10 | `riskconfig.json` ağırlıkları başlangıç tahmini | Tüm ekip | Pilot oturumda ayarlanması, deneylerde sabit tutulması |
| S-11 | Ajan aynı göstergeyi her sinyalde bildirirse her seferinde olay oluşur | Yağmur (Y2–Y4) | **Çözüldü (Y3):** gösterge yalnızca ilk görüldüğünde ve kaybolup yeniden göründüğünde olay oluyor (K-22) |
| S-12 | Eşleştirme kodu ucu (`POST /api/sessions/{id}/agent-code`) E2 gelene kadar yalnızca Development'ta açıktı | Esma (E2), Yağmur | **Çözüldü (E2):** aday rolü ve oturum sahipliği kontrolü (K-20) |
| S-13 | GAB FR-26: 5 dakikadan uzun kesinti "uzun kesinti olayı" üretmeli; ortak listede tür yok | Esma (E4), Ayşe | **Karar (E4):** ayrı tür eklenmedi; `CONNECTION_LOST` süresiyle yazılıyor, süre çarpanı ağırlaştırıyor (K-24). Gerekirse pilot oturumda ağırlık ayarı |
| S-14 | `POST /api/agent/pair` eşleşme kimliği dönüyor ama ajana henüz bir anahtar vermiyor | Yağmur (Y2) | **Çözüldü (Y2):** anahtar eşleşmede üretilip yanıtta veriliyor; veritabanında özeti (K-21) |
| S-15 | Davet e-postası sahte gönderici ile loga yazılıyor; davet yeniden gönderme ucu yok | Esma | **Çözüldü (UI1):** `SMTP_HOST` tanımlıysa SMTP ile gönderim; `POST /api/users/{id}/invite` (K-49) |
| S-16 | `AgentPairing.EncryptedSessionKey` artık kullanılmıyor (K-21: veritabanında yalnızca özet) | Ayşe, Yağmur | **Çözüldü (A5, K-50):** göç `A5_AjanAnahtariSutunuKaldirildi` ile kaldırıldı. GAB nesne modeli yalnızca anahtar özeti tutuyor |
| S-17 | Ajan oturum anahtarları tek API sürecinin belleğinde; API yeniden başlarsa ya da birden fazla örnekle çalışırsa doğrulanamıyor | Yağmur, Esma | Proje tek örnekle çalışıyor; gerekirse paylaşılan önbellek (ör. Redis) ya da ajanın yeniden eşleşmesi. Y6'da yeniden değerlendirildi: tek örnek için kabul edilen risk; API yeniden başlarsa ajan sinyalleri reddedilir ve `AGENT_SIGNAL_LOST` yazılır, yeniden eşleşme gerekir |
| S-18 | `vpn-ip-blocks.json` yalnızca örnek bloklar içeriyor; gerçek VPN/veri merkezi listesinin kaynağı belirlenmedi (FR-23, İstenen) | Yağmur, Ayşe | **Karar (A5, K-50):** kaynak bulut sağlayıcılarının resmî listeleri (AWS, Google Cloud, Azure); liste denemeden önce doldurulup kaynak ve tarih dosyaya yazılacak. Ev/mobil IP'li VPN'i yakalamaz, asıl katman ajan |
| S-16 | Rıza/eşleştirme/doğrulama adımında kalıp son başlangıç zamanını kaçıran oturum açık kalıyor (süre başlamadığı için otomatik teslim yok) | Esma, Ayşe (A4) | **Karar (A4):** listede ve raporda `NotStarted` olarak gösteriliyor, karar verilemiyor (K-31). Zamanlanmış görevle iptal istenirse durum makinesine geçiş gerekiyor (S-23) |
| S-19 | Yüz doğrulamada `passed` kararını kim veriyor: vision mı, API mi? `Verification.Passed` yorumu "sonuç sunucuda eşiklere göre belirleniyor" diyor | Ayşe (A3), Dilan (D2) | **Çözüldü (A3):** kararı vision veriyor (`config.yaml`), API skorları, sonucu ve `reason`'ı kaydediyor; API'de eşik yok (K-27) |
| S-20 | Kamera olay kuralları ("art arda 3 ölçümde yüz yok", "art arda 5 ölçümde bakış sapması") nerede çalışacak? | Ayşe, Dilan (D4) | **Çözüldü (D4):** kurallar API'de (CameraEpisodeTracker), bölüm bitince süresiyle tek kayıt (K-45) |
| S-21 | `POST /internal/analyze/frame` isteğinde `referenceVector` D4 kartında yok, ama vision vektör saklamadığı için 60 sn'lik kimlik kontrolünde gerekli | Ayşe, Dilan (D4) | Yalnızca `tasks` içinde `identity` varken gönderilsin; vision bu durumda alanı zorunlu tutuyor |
| S-22 | Ses parçasının uzunluğu ve biçimi belirlenmedi | Yağmur (S4), Dilan (D5) | **Çözüldü (S4):** ~1 sn WebM/Opus, her parça kendi başına tam dosya; API WebM ve WAV kabul ediyor, en fazla 256 KiB (K-30). Vision 16 kHz mono'ya kendisi dönüştürüyor. D5'te doğrulandı: vision her parçayı ayrı çözüyor, WebM'de Opus ve WAV'da PCM kabul ediyor, en fazla 10 sn (K-51) |
| S-23 | Biyometrik rıza geri alınınca `AgentPairing` ve `IdentityVerification` adımındaki oturumlar iptal edilemiyor: durum makinesinde bu adımlardan `Cancelled` geçişi yok (GAB 3.4.4) | Ayşe (A3), Esma (E4) | **Çözüldü (K-62):** durum makinesine `AgentPairing → Cancelled` ve `IdentityVerification → Cancelled` eklendi; rıza geri alınınca bu adımlardaki oturum da iptal ediliyor, aday yeniden başlayabiliyor |
| S-24 | Tarayıcı ses parçasını WebM/Opus olarak kaydedemiyorsa (`MediaRecorder` yok ya da `audio/webm` desteklenmiyor) ses gönderilmiyor; kareler gidiyor | Yağmur (S4), Dilan (D5) | **Çözüldü (D5, K-52):** kareler gelirken 10 sn ses parçası gelmezse ses kaynaklı `MONITORING_GAP` (`code: NO_AUDIO`), ses gelince süresiyle tek kayıt; izin ve bağlantı kesintisiyle çakışmıyor. Tarayıcıda WAV'a dönüştürme yapılmadı; desteklenen tarayıcılar S4 denemesine göre |
| S-25 | GAB 3.3.8: "Silinen veriler en geç 7 gün içinde yedeklerden de çıkar" | Yağmur (E1b), Ayşe | **Çözüldü (A5, K-50):** proje yedek almıyor; elle alınan yedek en fazla 7 gün, şifreli diskte (README "Veritabanı yedekleri") |
| S-26 | GAB'da olaylar ve kararlar "saklama süresi sonunda (itiraz süreci bitmişse)" siliniyor; itiraz (FR-32) henüz yok | Ayşe, Esma | Şimdilik saklama süresi itirazı beklemiyor (K-32). FR-32 eklenirse açık itirazı olan oturum saklama görevinde atlanmalı |
| S-27 | GAB 3.3.2: reddedilen istekler denetim kaydına yazılmalı | Ayşe, Esma | **Çözüldü (A5, K-50):** GAB'da yazdığı gibi her 401 ve 403 `access.denied` olarak kayda giriyor; büyümeyi 1 yıllık saklama sınırlıyor |
| S-28 | Web kayıt fotoğrafı formu `biometricConsent` ve `textVersion` alanlarını gönderiyor, API `consent` ve `consentTextVersion` bekliyor; tarayıcıdan yükleme rıza hatası alır | Şeyma (S2), Ayşe (A3) | **Çözüldü (UI1, K-62'de doğrulandı):** fotoğrafı yönetici yüklüyor (`POST /api/users/{id}/photo`); aday rızayı JSON ile veriyor (`POST /api/me/biometric-consent`, `{ textVersion }`), sürüm `GET /api/consent-texts/Biometric`'ten. Alan adları API ile aynı |
| S-29 | Sorular kamera/mikrofon açılmadan önyüzde gizleniyor, ama sunucu `InProgress`'te soruları yine döndürüyor; değiştirilmiş bir istemci kamera açmadan soruları okuyabilir | Yağmur (S4), Esma (E4) | **Çözüldü (A5, K-50):** sunucu soruları yalnızca son 15 sn'de kamera karesi kabul edilen oturuma veriyor; önyüz ilk karede oturumu yeniden okuyor. GAB 3.3.2 ve FR-17'ye dayanıyor; tarayıcıda sahte kamerayla denendi |
| S-30 | Risk ağırlıkları şu an platform geneli ve salt okunur (`riskconfig.json`, K-41); Stitch 29 sınav başına düzenleme gösteriyordu | Ayşe | **Çözüldü (UI1):** `GET/PUT/DELETE /api/exams/{id}/risk-settings`; ilk oturumdan sonra kilitli, böylece bir sınavın bütün skorları aynı ayarla (K-49) |
| S-31 | API'nin hata metinleri (ProblemDetails) yalnızca Türkçe; İngilizce arayüzde istemci genel metin gösteriyor | Ekip | **Çözüldü (UI1):** istemci `Accept-Language` gönderiyor, sunucu `title`/`detail`'ı çeviriyor (K-48) |
| S-32 | Uzak erişim servisleri: AnyDesk'in servisi (`AnyDesk.exe`, SYSTEM) aday uygulamayı açmasa da `FORBIDDEN_APP` üretiyor ve aday onu tepsiden kapatamıyor; TeamViewer'ın servisi (`TeamViewer_Service.exe`) gösterge üretmiyordu (Y7a, senaryo 04) | Yağmur | **Çözüldü (Y7a):** `TeamViewer_Service.exe` listeye eklendi; iki araç için düzeltme metni servisi "Hizmetler"den durdurmayı anlatıyor (`IndicatorAdvice`). Servis durdurulunca gösterge kayboluyor (senaryo 04b, 04c) |
| S-33 | Adayın saati 30 sn'den fazla kaymışsa (`AgentSignalService.MaxClockSkew`) bütün sinyaller `stale` diye reddediliyordu: her biri `AGENT_SIGNAL_INVALID` ve risk puanı, gerçek göstergeler kaydedilmiyordu (Y7a, senaryo 14: 2 dk farkla 35 sn'de risk 95) | Yağmur (Y2) | **Çözüldü (Y7a, K-53):** ajan imza zamanını sunucu yanıtlarının `Date` başlığına göre veriyor; API değişmedi. Konuk saati 83 sn ileriyken 10 sinyalin 10'u geçerli (senaryo 14b) |
