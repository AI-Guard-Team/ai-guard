<p align="center">
  <img src="docs/img/logo.png" alt="AI-Guard" width="120">
</p>

<h1 align="center">AI-Guard</h1>

<p align="center">
  <b>Çevrim içi sınavlar için sıfır güven mimarisine dayalı, görüntü işleme destekli<br>kopya tespit ve risk tabanlı değerlendirme platformu</b>
</p>

<p align="center">
  <a href="https://github.com/AI-Guard-Team/ai-guard/actions/workflows/ci.yml"><img src="https://github.com/AI-Guard-Team/ai-guard/actions/workflows/ci.yml/badge.svg?branch=dev" alt="CI"></a>
  <img src="https://img.shields.io/badge/.NET-8.0-512BD4?logo=dotnet&logoColor=white" alt=".NET 8">
  <img src="https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white" alt="React 19">
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" alt="Python 3.11">
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 16">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose">
  <img src="https://img.shields.io/badge/KVKK-uyumlu%20tasar%C4%B1m-2E7D32" alt="KVKK">
</p>

<p align="center">
  <a href="#öne-çıkan-özellikler">Özellikler</a> ·
  <a href="#hızlı-başlangıç">Hızlı başlangıç</a> ·
  <a href="#ekran-turu">Ekran turu</a> ·
  <a href="#mimari">Mimari</a> ·
  <a href="#değerlendirme-sonuçları">Sonuçlar</a> ·
  <a href="#belgeler">Belgeler</a>
</p>

---

## Genel bakış

Çevrim içi sınavlarda kopya artık yalnızca masadaki telefona bakmak değil. Sanal makine, uzak masaüstü, odadaki ikinci bir kişi ya da kimlik doğrulamada kameraya tutulan bir fotoğraf, yalnızca sekme değişikliğini izleyen çözümleri kolayca aşabiliyor. Canlı gözetim ise değerlendiriciyi sınav boyunca ekran başına bağlıyor.

**AI-Guard**, Genel Yetenek ve İngilizce Yeterlilik sınavları için geliştirilmiş hibrit bir platformdur: web tabanlı bir sınav uygulaması ve adayın bilgisayarında çalışan bir güvenlik ajanı (Windows ve macOS). Sınav boyunca beş kaynaktan gelen sinyalleri sunucuda birleştirir ve riskli oturumları sınav bittikten sonra gerekçesi ve kanıtıyla değerlendiriciye sunar.

| | |
|---|---|
| 🛡️ **Sıfır güven** | Her erişim kararı doğrulanmış bir sinyale dayanır. İstemcinin söylediğine, imzasız ajan sinyaline ya da aday bilgisayarının saatine güvenilmez. |
| 📊 **Açıklanabilir risk** | Kamera, mikrofon, tarayıcı, cihaz ve ağ olayları tek bir risk skorunda birleşir. Her olayın skora katkısı, gerekçesi ve kanıt karesi görünür. |
| 👩‍⚖️ **Kararı insan verir** | Sistem kopya kararı vermez ve kopyayı engellediğini iddia etmez. Riskli oturumu öne çıkarır, kararı değerlendiriciye bırakır. |
| 🔒 **Gizlilik öncelikli** | Sürekli video veya ses kaydı yok. Yalnızca olay anının karesi şifreli saklanır ve süresi dolunca otomatik silinir. |

> [!NOTE]
> AI-Guard, Doğuş Üniversitesi Yazılım Mühendisliği Bölümü **YM 491 Araştırma Projesi** kapsamında geliştirilmiştir (2026–2027 Güz). Tespit edilen bir olay kopya kanıtı değildir; sistem bir karar destek aracıdır.

---

## Öne çıkan özellikler

| Alan | Özellikler |
|---|---|
| **Sınav yönetimi** | Davetle hesap açma · rol tabanlı yetkilendirme (Yönetici, Değerlendirici, Aday) · çoktan seçmeli sorular · gün aralıklı erişim penceresi · aday başına tek oturum hakkı |
| **Kimlik doğrulama** | Kayıt fotoğrafından şifreli referans yüz vektörü · sınav başında canlılık testi (fotoğraf ve ekran saldırılarına karşı) · yüz eşleştirme · kesintiden dönüşte yeniden doğrulama |
| **Kamera ve ses** | Yüz yok · birden fazla yüz · bakış sapması · telefon · kimlik uyuşmazlığı · konuşma tespiti (konuşmacı tanıma yok, ses saklanmaz) |
| **Tarayıcı** | Sekmeden çıkma · tam ekrandan çıkma · kopyala-yapıştır · sağ tık · kamera/mikrofon iznini kaldırma |
| **Güvenlik ajanı** | Sanal makine · uzak masaüstü ve ekran paylaşımı yazılımları · sanal kamera · VPN, vekil sunucu ve tünel · HMAC imzalı sinyal |
| **Ağ** | Oturum boyunca IP değişimi · bilinen VPN/veri merkezi IP blokları (denetim çalışır; adres listesi örnek düzeyindedir) |
| **Değerlendirme** | Zamanla azalan açıklanabilir risk skoru · sınava özel ağırlık ve eşik · SignalR ile anlık bildirim · olay zaman çizelgesi · kanıt kareleri · yanlış alarm · Temiz / Şüpheli / İhlal kararı |
| **Raporlama** | Aday raporu (PDF, Excel, yazdır) · sınavın toplu raporu (CSV) · değiştirilemez denetim kaydı |
| **Dayanıklılık** | Bağlantı kesintisine dayanıklı sıralı cevap kuyruğu · sunucu saatine bağlı süre · görüntü servisi ya da ajan durduğunda sınav kesilmez |
| **Veri koruma** | Ayrı açık rıza ve sürümlü rıza metinleri · AES-256-GCM ile şifreli kanıt · saklama süresi dolunca otomatik silme · alternatif sınav yöntemi |

---

## Hızlı başlangıç

**Gereksinim:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) (ya da Podman) ve Git.

```bash
git clone https://github.com/AI-Guard-Team/ai-guard.git
cd ai-guard
docker compose --env-file .env.example up -d --build
```

İlk derleme, görüntü servisinin model dosyalarını kaynaklarından indirip hazırladığı için birkaç dakika sürer. Ardından:

| Servis | Adres | Açıklama |
|---|---|---|
| Arayüz | **http://localhost:5173** | Aday, değerlendirici ve yönetici ekranları |
| API | http://localhost:8080/health | `Healthy` dönmeli. Yalnızca bu bilgisayara açık |
| Görüntü servisi | yalnızca iç ağda | Bilgisayardan erişilemez; ona yalnızca API erişir |
| PostgreSQL | `localhost:5432` | Yalnızca bu bilgisayara açık; veri kalıcı birimde |

**Deneme hesapları** (Development ortamında otomatik yüklenir; şifre `.env`'deki `Seed__DefaultPassword`):

| Rol | E-posta |
|---|---|
| Yönetici | `admin@aiguard.local` |
| Değerlendirici | `reviewer@aiguard.local` |
| Aday | `aday1@aiguard.local` … `aday12@aiguard.local` |

> [!IMPORTANT]
> `.env.example` yalnızca denemek içindir. Gerçek kullanımda `.env` oluşturup bütün `change_me` değerlerini değiştirin. `.env` dosyası asla commit edilmez. Ayrıntılar: [Geliştirme ortamı](#geliştirme-ortamı).

---

## Ekran turu

> Görüntüler teslim edilen yazılımdan deneme hesaplarıyla alınmıştır. Kamera görüntülerindeki ve kanıt karelerindeki yüzler bulanıklaştırılmıştır.

### 🔑 Giriş ve hesap

Açık kayıt yoktur: hesapları yönetici açar, kullanıcı e-postasına gelen **tek kullanımlık davet bağlantısıyla** şifresini belirler. Arayüz Türkçe ve İngilizce, açık ve koyu temalıdır.

| Giriş | Davetle hesabı etkinleştirme | Şifremi unuttum |
|:---:|:---:|:---:|
| ![Giriş](docs/img/ekranlar/giris/giris.webp) | ![Davetle şifre belirleme](docs/img/ekranlar/giris/davet-sifre-belirleme.webp) | ![Şifremi unuttum](docs/img/ekranlar/giris/sifremi-unuttum.webp) |
| 15 dk erişim ve tek kullanımlık yenileme belirteci; 5 hatalı denemede hesap kilidi | Davet 72 saat geçerli; şifre kuralları yazarken işaretlenir | E-postanın kayıtlı olup olmadığı belli edilmez |

### 🧭 Yönetici

Yönetici sınavları kurar, kullanıcıları yönetir, kayıt fotoğraflarını yükler ve raporları inceler.

![Yönetici ana sayfası](docs/img/ekranlar/yonetici/ana-sayfa.webp)

**Sınav oluşturma** dört adımlık bir sihirbazla yapılır:

| ① Genel bilgiler | ② Sorular |
|:---:|:---:|
| ![Sınav genel bilgileri](docs/img/ekranlar/yonetici/sinav-genel-bilgiler.webp) | ![Sınav soruları](docs/img/ekranlar/yonetici/sinav-sorular.webp) |
| Ad, tür, süre, erişim penceresi ve kanıtların saklanacağı gün sayısı. Takvim şeridi son başlangıç zamanını gösterir. | Çoktan seçmeli sorular eklenir, düzenlenir, sıralanır. Doğru cevap adaya hiçbir zaman gönderilmez. |
| **③ Atamalar** | **④ Risk ayarları** |
| ![Sınav atamaları](docs/img/ekranlar/yonetici/sinav-atamalar.webp) | ![Sınav risk ayarları](docs/img/ekranlar/yonetici/sinav-risk-ayarlari.webp) |
| Adaylar ve değerlendiriciler atanır. Değerlendirici yalnızca atandığı sınavı görür. | Olay ağırlıkları, azalma hızı ve oturum eşiği bu sınava özel ayarlanır. İlk oturumdan sonra kilitlenir; bütün adaylar aynı kuralla puanlanır. |

| Sınavlar | Kullanıcılar |
|:---:|:---:|
| ![Sınavlar](docs/img/ekranlar/yonetici/sinavlar.webp) | ![Kullanıcılar](docs/img/ekranlar/yonetici/kullanicilar.webp) |
| Erişime açık, planlanmış ve sona ermiş sınavlar | Davet, rol değişikliği, pasife alma. Adayın **kayıt fotoğrafını yönetici yükler**, ama yalnızca aday biyometrik rızasını verdikten sonra. |
| **Aday raporu** | **Platform ayarları** |
| ![Aday raporu](docs/img/ekranlar/yonetici/aday-raporu.webp) | ![Platform ayarları](docs/img/ekranlar/yonetici/platform-ayarlari.webp) |
| Sonuç, risk skoru, gerekçeler, olay özeti, karar ve notlar. **PDF** ve **Excel** olarak indirilir. | Alternatif sınav yöntemi, destek iletişimi ve ajan indirme adresleri |

![Denetim kaydı](docs/img/ekranlar/yonetici/denetim-kaydi.webp)

**Denetim kaydı:** Giriş, rol değişikliği, fotoğraf yükleme, karar, rapor görüntüleme, veri silme ve reddedilen istekler kayda geçer. Kayıt veritabanı düzeyinde değiştirilemez; yönetici yalnızca okuyabilir.

### 🎓 Aday: sınavdan önce

Adayın kimliği, sınav sorumlusunun yüklediği kayıt fotoğrafıyla doğrulanır. Bunun için önce **biyometrik açık rıza** gerekir (KVKK m. 6).

| ① Sınav fotoğraf bekliyor | ② Açık rıza | ③ Aydınlatma metni |
|:---:|:---:|:---:|
| ![Sınavlarım](docs/img/ekranlar/aday/sinavlarim-fotograf-gerekli.webp) | ![Kayıt fotoğrafı ve rıza](docs/img/ekranlar/aday/kayit-fotografi-riza.webp) | ![Biyometrik aydınlatma metni](docs/img/ekranlar/aday/biyometrik-aydinlatma-metni.webp) |
| Fotoğraf yüklenmeden sınav başlatılamaz; ekran nedenini söyler | Aday rızasını verir, sınav sorumlusu fotoğrafı yükler | Metin sürümlüdür; adayın hangi sürümü onayladığı kayda geçer |
| **④ Şablon hazır** | **⑤ Sınava hazır** | |
| ![Kayıt fotoğrafı hazır](docs/img/ekranlar/aday/kayit-fotografi-hazir.webp) | ![Sınava başlamaya hazır](docs/img/ekranlar/aday/sinavlarim-baslamaya-hazir.webp) | |
| Fotoğraf saklanmaz, yalnızca şifreli yüz vektörü tutulur. Rıza istenildiği an geri alınabilir. | Pencere açıksa sınav öncesi adımlar başlar. Süre henüz işlemez. | |

### 📝 Aday: sınav günü

Sınavdan önce dört kısa adım vardır; sağdaki "sınava giriş kartı" adayın hangi adımda olduğunu gösterir.

| ① Aydınlatma ve açık rıza | ② Güvenlik ajanı |
|:---:|:---:|
| ![Adım 1: aydınlatma ve rıza](docs/img/ekranlar/sinav-akisi/adim1-aydinlatma-ve-riza.webp) | ![Adım 2: güvenlik ajanı](docs/img/ekranlar/sinav-akisi/adim2-guvenlik-ajani.webp) |
| Hangi verinin neden işlendiği anlatılır. Rıza vermeyen adayın **hakkı yanmaz**; alternatif yönteme yönlendirilir. | Ajan indirilip çalıştırılır (yönetici izni gerekmez). Tarayıcı tek kullanımlık kodu yalnızca `127.0.0.1`'deki ajana iletir; böylece ajanın **aynı bilgisayarda** olduğu doğrulanır. |
| **② Ajansız devam** | **③ Hazırlık** |
| ![Adım 2: ajansız devam](docs/img/ekranlar/sinav-akisi/adim2-ajansiz-devam.webp) | ![Adım 3: hazırlık](docs/img/ekranlar/sinav-akisi/adim3-hazirlik.webp) |
| Ajan çalışmazsa aday gerekçe yazarak devam eder. Oturum "ajansız" işaretiyle skordan bağımsız incelemeye düşer. | Sınav kuralları ve sınav sırasında nelerin kayda geçtiği gösterilir. |

| ④ Kimlik doğrulama |
|:---:|
| ![Adım 4: kimlik doğrulama](docs/img/ekranlar/sinav-akisi/adim4-kimlik-dogrulama.webp) |
| Birkaç karede **canlılık testi** (kameraya tutulan fotoğraf veya ekran reddedilir) ve kayıt fotoğrafıyla **yüz eşleştirme**. İkisi de geçerse süre başlar. Başarısız deneme kanıt karesiyle kayda geçer. |

| Sınav ekranı | İlerleme ve işaretleme |
|:---:|:---:|
| ![Sınav ekranı](docs/img/ekranlar/sinav-akisi/sinav-ekrani.webp) | ![Sınav ilerlemesi](docs/img/ekranlar/sinav-akisi/sinav-ilerleme.webp) |
| Süre sunucu saatine göre işler. Kamera, ajan ve bağlantı durumu üst şeritte. | Cevap kâğıdı cevaplanan ve "daha sonra dön" ile işaretlenen soruları gösterir. |
| **Teslim onayı** | **Teslim edildi** |
| ![Teslim onayı](docs/img/ekranlar/sinav-akisi/teslim-onayi.webp) | ![Sınav teslim edildi](docs/img/ekranlar/sinav-akisi/teslim-edildi.webp) |
| Cevaplanan, boş ve işaretli soru sayıları | Kamera ve mikrofon kapanır. Süre dolarsa sınav kendiliğinden teslim edilir. |

<details>
<summary><b>Sınav sırasında arka planda neler oluyor?</b></summary>

<br>

- **Kamera ve ses:** Saniyede bir kamera karesi ve kısa ses parçaları sunucuya gider; analiz edilip hemen silinir. Yalnızca olay anının karesi şifreli saklanır.
- **İzin kaldırılırsa:** Kamera ya da mikrofon izni kaldırılırsa sorular gizlenir ve izinsiz geçen süre kayda geçer.
- **Bağlantı koparsa:** Cevaplar tarayıcıda sırayla bekler. Dönüşte kimlik yeniden doğrulanır ve sınav aynı oturumda kaldığı yerden sürer.
- **Ajan:** Ajan birkaç saniyede bir imzalı sinyal gönderir. Sinyal kesilirse ya da imzası geçersizse bu da olay olarak kaydedilir.
- **Riskli olsa da sınav kesilmez:** Skor eşiği aşsa da sınav kesilmez. Oturum riskli işaretlenir ve sınav bitince değerlendiricinin önüne gelir.

</details>

### 🔍 Değerlendirici

Değerlendiricinin sınav sırasında ekran başında olması gerekmez. Sınav bittikten sonra yalnızca atandığı sınavların oturumlarını inceler.

| Genel bakış | Sınavlar |
|:---:|:---:|
| ![Değerlendirici genel bakış](docs/img/ekranlar/degerlendirici/genel-bakis.webp) | ![Değerlendirici sınav listesi](docs/img/ekranlar/degerlendirici/sinavlar.webp) |
| **İnceleme paneli** | **Anlık bildirim** |
| ![İnceleme paneli](docs/img/ekranlar/degerlendirici/inceleme-paneli.webp) | ![Yeni oturum düştü](docs/img/ekranlar/degerlendirici/yeni-oturum.webp) |
| Karar bekleyen ve işaretli oturumlar en üstte. İşaretler rozet olarak görünür ve süzülebilir. | Riskli bir oturum bittiğinde panel SignalR ile sayfa yenilenmeden güncellenir. |

**Oturum ayrıntısı:**

<p align="center">
  <img src="docs/img/ekranlar/degerlendirici/oturum-detayi.webp" alt="Değerlendiricinin oturum ayrıntısı" width="900">
</p>

- **Olay çizelgesi:** Olaylar kaynağına göre (kamera, ses, tarayıcı, cihaz, ağ, sistem) zaman ekseninde gösterilir; üstteki çizgi risk skorunun değişimidir.
- **Kanıt kareleri:** Kısa ömürlü, imzalı bağlantıyla açılır.
- **Yanlış alarm:** İşaretlenen olay silinmez; skordan çıkar ve kimin işaretlediği kayda geçer.
- **Karar:** Değerlendirici not ekler ve **Temiz / Şüpheli / İhlal** kararını bir kez verir.

<details>
<summary><b>Oturum ayrıntısının tam sayfası</b></summary>

<br>

![Oturum ayrıntısı, tam sayfa](docs/img/ekranlar/degerlendirici/oturum-detayi-tam.webp)

</details>

---

## Mimari

```mermaid
flowchart TB
    subgraph aday["Adayın bilgisayarı · güvenilmeyen ortam"]
        tarayici["Tarayıcı<br/>React + TypeScript"]
        ajan["Güvenlik ajanı (.NET)<br/>Windows · macOS<br/>127.0.0.1:47321"]
        tarayici -- "eşleştirme kodu<br/>yalnızca yerel uç" --> ajan
    end

    personel["Değerlendirici ve yönetici<br/>tarayıcısı"]

    subgraph sunucu["Sunucu · Docker Compose"]
        web["web · nginx<br/>önyüz + ters vekil"]
        api["api · ASP.NET Core 8<br/>REST + SignalR<br/>durum makinesi · olay kuralları · risk motoru"]
        vision["vision · FastAPI<br/>yalnızca iç ağ<br/>MediaPipe · ArcFace · MiniFASNet<br/>YOLO11n · Silero VAD"]
        db[("PostgreSQL 16")]
        kanit[("Kanıt deposu<br/>AES-256-GCM")]
        web --> api
        api -- "X-Service-Key" --> vision
        api --> db
        api --> kanit
    end

    tarayici -- "HTTPS · JWT<br/>cevap, kare, ses, olay" --> web
    ajan -- "HTTPS · HMAC imzalı sinyal" --> web
    personel -- "HTTPS · JWT · SignalR" --> web
```

### Teknoloji yığını

| Katman | Teknolojiler |
|---|---|
| **Önyüz** | React 19 · TypeScript · Vite · SignalR istemcisi · tarayıcı MediaDevices API · Docker'da nginx |
| **Ana arka uç** | ASP.NET Core (.NET 8) · Entity Framework Core · SignalR · katmanlı mimari (`Api`, `Application`, `Domain`, `Infrastructure`) |
| **Görüntü ve ses servisi** | Python 3.11 · FastAPI · ONNX Runtime · MediaPipe · ArcFace · Silent-Face-Anti-Spoofing (MiniFASNet) · YOLO11n · Silero VAD |
| **Güvenlik ajanı** | .NET · ortak çekirdek + Windows ve macOS modülleri · tek dosya `.exe` ve `.pkg` |
| **Veri** | PostgreSQL 16 · EF Core göçleri · şifreli dosya deposu |
| **Altyapı** | Docker Compose · GitHub Actions (her PR'da derleme ve test) |

Modellerin hiçbiri sıfırdan eğitilmedi; önceden eğitilmiş modeller ONNX biçiminde çalıştırılıyor. Görüntü servisi durum tutmuyor; olay kuralları ve risk motoru ana arka uçta.

<details>
<summary><b>Oturumun yaşam döngüsü</b></summary>

<br>

Oturum durumu yalnızca durum makinesinden değişir; tabloda olmayan bir geçiş reddedilir.

```mermaid
stateDiagram-v2
    [*] --> ConsentPending: sınav açılır
    ConsentPending --> AgentPairing: açık rıza
    ConsentPending --> Cancelled: rıza reddi (hak yanmaz)
    AgentPairing --> IdentityVerification: ajan eşleşti / gerekçeyle devam
    IdentityVerification --> InProgress: canlılık + yüz eşleşmesi (süre başlar)
    InProgress --> PermissionPending: kamera/mikrofon izni kalktı
    PermissionPending --> InProgress: izin geri verildi
    InProgress --> Disconnected: 30 sn istek yok
    Disconnected --> InProgress: yeniden doğrulama
    InProgress --> Completed: teslim / süre doldu
    PermissionPending --> Completed: süre doldu
    Disconnected --> Completed: süre doldu
    AgentPairing --> Cancelled: biyometrik rıza geri alındı
    IdentityVerification --> Cancelled: biyometrik rıza geri alındı
    InProgress --> Cancelled: biyometrik rıza geri alındı
    PermissionPending --> Cancelled: biyometrik rıza geri alındı
    Disconnected --> Cancelled: biyometrik rıza geri alındı
    Completed --> Decided: değerlendirici kararı
    Cancelled --> [*]
    Decided --> [*]
```

</details>

---

## Değerlendirme sonuçları

Sistemin bileşenleri ölçülebilir hipotezlerle sınandı. Sonuçlar, hedefi tutturamayanlar dahil, olduğu gibi raporlandı.

| Değerlendirme | Hedef | Sonuç | Durum |
|---|---|---|---|
| **H1 · Canlılık tespiti** (CelebA-Spoof test kümesi, 67.170 görüntü) | Normal ışıkta ACER < %10; düşük ışıkta hata artar | ACER %23,86 · düşük ışıkta APCER %30,7 → %11,4 (artmadı, azaldı) | ❌ Doğrulanmadı |
| **H2 · Olay tespiti** (46 senaryolu + 46 temiz oturum) | Duyarlılık > 0,85 (bakış > 0,75); yanlış alarm < 2/saat | Yüz yok **0,99** · birden fazla yüz **0,88** · konuşma **0,92** · telefon 0,81 · bakış 0,48 · yanlış alarm 26,4/saat | ⚠️ Kısmen |
| **H3 · Olay işleme gecikmesi** (60 koşu, Locust) | 25 aday, 1 kare/sn'de p95 < 3 sn | p95 **215 ms** (2 kare/sn'de 268 ms) | ✅ Desteklendi |
| **Ajan · Windows** (14 senaryo) | Tanımlı göstergeler olay üretir; işlemci < %5 | Göstergeler doğru tespit edildi; işlemci **%0,6** | ✅ Karşılandı |
| **Ajan · macOS** (12 senaryo) | Tanımlı göstergeler olay üretir | 12/12 beklenen sonuç; yanlış alarm **0** | ✅ Karşılandı |
| **Güvenlik testleri** (OWASP Top 10, ZAP) ve teslim öncesi arka uç denetimi (K-62) | Kritik veya yüksek riskli açık kalmaz | İki çalışmanın kapanışında da kritik/yüksek açık yok | ✅ Karşılandı |

<details>
<summary><b>Deney 3: koşullara göre gecikme</b></summary>

<br>

| Aday | Kare/sn | Ortalama (ms) | p95 (ms) | İşlenemeyen kare |
|---:|---:|---:|---:|---:|
| 10 | 1 | 63 | 147 | %0,00 |
| 10 | 2 | 66 | 157 | %0,09 |
| **25** | **1** | **90** | **215** | **%0,00** |
| 25 | 2 | 108 | 268 | %0,72 |
| 50 | 1 | 272 | 728 | %1,9 |
| 50 | 2 | 479 | 1 090 | %32,7 |

![Olay gecikmesinin 95. yüzdeliği](docs/deney3/gecikme_p95_ms.png)

Darboğaz görüntü servisinin işçi sayısı. Sunucuya 8 çekirdek ve 12 GB bellek verildi (hedef 16 GB idi); grafik işlemcisi kullanılmadı. Yük ayrı bir bilgisayardan (4 çekirdek, 16 GB) aynı Wi-Fi ağı üzerinden üretildi; ağ gecikmesi sonuca dahildir.

Sınırlılıklar: planlanan on videonun üçü yüz netliği eşiğinin altında kaldığı için ölçüm yedi videoyla yapıldı. 50 aday ve 2 kare/sn koşulunda planlanan yükün yalnızca %67'si uygulanabildi (aday başına fiilen ~1,35 kare/sn). Ajan sinyalleri, tarayıcı olayları ve cevap gönderimi yüke katılmadı.

</details>

Ayrıntılı raporlar:
- **Deney 1:** [sonuçlar](docs/deney1/sonuc-celeba-spoof.md)
- **Deney 2:** [sonuçlar](docs/deney2/sonuclar.md)
- **Deney 3:** [sonuçlar](docs/deney3/README.md)
- **Ajan değerlendirmeleri:** [Windows](docs/y7a-windows-degerlendirme.md) · [macOS](docs/y7b-macos-degerlendirme.md)
- **Güvenlik testleri:** [rapor](docs/y6-guvenlik-testleri.md)

---

## Güvenlik ve gizlilik

| Alan | Uygulama |
|---|---|
| **Kimlik doğrulama** | PBKDF2 şifre özeti · 15 dk erişim belirteci · tek kullanımlık yenileme belirteci (tekrar kullanımda bütün oturumlar kapanır) · girişte ve şifre değiştirmede 5 hatada 15 dk kilit · IP başına hız sınırı · güvenlik damgası: şifre değişince ya da sıfırlanınca eski erişim belirteçleri süresi dolmadan reddedilir · "şifremi unuttum" yanıt süresi e-postanın kayıtlı olup olmadığını belli etmez |
| **Yetkilendirme** | Her uç varsayılan olarak giriş ister · roller GAB erişim matrisinden policy olarak · kayıt düzeyinde sahiplik kontrolü · bütün uçları tarayan erişim matrisi testi |
| **İstemciye güvenmeme** | Süre, skor ve cevap zamanı sunucuda · tarayıcı yalnızca beş olay türü gönderebilir; tür, süre ve hız sunucuda denetlenir |
| **Ajan** | Yalnızca `127.0.0.1` · Host ve Origin kontrolü (DNS rebinding'e karşı) · HMAC imzalı, ±30 sn, tek kullanımlık sinyal |
| **Kanıt** | AES-256-GCM ile şifreli dosya · panelde 5 dakikalık imzalı bağlantı |
| **Altyapı** | Görüntü servisi dış ağa kapalı ve servis anahtarlı · veritabanı ve API portları yalnızca sunucuya açık · yetkisi kısıtlı veritabanı kullanıcısı · nginx'te CSP ve güvenlik başlıkları · `/api/` istek gövdesi en fazla 6 MB |
| **Denetim** | Kritik işlemler ve reddedilen istekler, veritabanı tetikleyicisiyle korunan değiştirilemez kayda yazılır. Girişsiz isteklerin reddi, kaydı şişirmemek için IP ve uç başına dakikada bir özet kayıtla tutulur |

**Veri yaşam döngüsü (6698 sayılı KVKK):**

| Veri | Saklama | Silinme |
|---|---|---|
| Kayıt fotoğrafı | Saklanmaz | Yüz vektörü çıkarılınca hemen |
| Referans yüz vektörü | Şifreli; hiçbir kullanıcı göremez | Son sınavdan 30 gün sonra ya da rıza geri alınınca |
| Kamera karesi ve ses | Yalnızca bellekte | Analizden hemen sonra |
| Kanıt karesi | AES-256-GCM ile şifreli dosya | Sınavın saklama süresi sonunda (varsayılan 30 gün) |
| Olaylar, doğrulama denemeleri ve ajan göstergeleri | Veritabanı | Sınavın saklama süresi sonunda |
| Skor, cevaplar, notlar ve karar | Veritabanı | Silinmez; sınav sonucudur |
| Rıza ve denetim kayıtları | Değiştirilemez kayıt | 1 yıl sonra. Geri alınan rızada süre geri alma anından sayılır; geçerli bir yüz vektörünün dayandığı rıza silinmez |

Biyometrik veri ve sınav izlemesi için ayrı açık rıza alınır; rıza vermeyen adaya biyometrik olmayan alternatif sınav yolu bırakılır. Saklama süresi dolan veriler günde bir çalışan görevle silinir; silme de denetim kaydına yazılır.

> [!NOTE]
> Bilinçli olarak kabul edilen riskler: ajan paketleri kod imzasızdır; HTTPS kurumun ters vekilinde sonlanır; ajan oturum anahtarı API sürecinin belleğindedir ve süreç yeniden başlarsa kaybolur; şifre değiştikten sonra açık bir SignalR bağlantısı belirtecin süresi dolana kadar (en fazla 15 dk) açık kalabilir, bu bağlantı aday adı içermeyen bildirim taşır. Ayrıntılar: [K-62](docs/MIMARI-KARARLAR.md).

---

## Geliştirme ortamı

### Gereksinimler

| Araç | Sürüm | Bölüm |
|---|---|---|
| .NET SDK | 8.0 (LTS) | `api`, `agent` |
| Node.js | 24 LTS (en az 22.22) | `web` |
| Python | 3.11 | `vision` |
| PostgreSQL | 16 | Docker kullanılmıyorsa `api` |

### Kendi değerlerinizle Docker

```bash
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
# .env içindeki change_me değerlerini değiştirin
docker compose up -d --build
```

- Şifrelerde `;` kullanmayın; bağlantı dizesini bozar.
- 5432 portu doluysa `.env` içinde `POSTGRES_PORT=5433` yapın.
- API, tabloların sahibi yerine yetkisi kısıtlı `aiguard_app` kullanıcısıyla bağlanır ([ayrıntılar](docs/veritabani-kullanicisi.md)).

<details>
<summary><b>Sık kullanılan Docker komutları</b></summary>

<br>

```bash
docker compose ps                    # durum
docker compose logs -f api           # api günlükleri
docker compose up -d --build api     # yalnızca api'yi yeniden derle
docker compose up -d --build web     # önyüzü yeniden derle
docker compose run --rm migrate      # yeni göçleri uygula
docker compose down                  # durdur (veri kalır)
docker compose down -v               # durdur ve veritabanını sil
```

- Risk ağırlıkları `api/src/AIGuard.Api/riskconfig.json` dosyasındadır; container'a salt okunur bağlıdır. Değiştirdikten sonra `docker compose restart api` yeterlidir.
- API, `X-Forwarded-For` başlığını yalnızca `web` container'ından (172.30.47.10) kabul eder. 172.30.47.0/24 ağı bilgisayarınızda başka bir şeyle çakışırsa `docker-compose.yml` içinde ikisi birlikte değiştirilmelidir.
- Podman'da aynı dosya `podman compose up -d --build` ile çalışır.

</details>

<details>
<summary><b>Docker olmadan: PostgreSQL 16</b></summary>

<br>

1. [postgresql.org](https://www.postgresql.org/download/windows/) adresinden **16.x, Windows x86-64** kurulumunu indirin.
2. **PostgreSQL Server** ve **Command Line Tools** yeterlidir. Port `5432` kalsın; şifrede Türkçe karakter kullanmayın.
3. **Locale** ekranında **`C`** seçin. Türkçe Windows'taki varsayılan (`Turkish_Türkiye.1254`) kurulumun "database cluster initialisation failed" uyarısıyla yarım kalmasına yol açabiliyor; kodlama yine UTF-8 olur.

Kurulum bu uyarıyla bittiyse, yönetici olarak açılmış PowerShell'de:

```powershell
$pg = "C:\Program Files\PostgreSQL\16"; $data = "$pg\data"
& "$pg\bin\initdb.exe" -D $data -U postgres -E UTF8 --locale=C -A scram-sha-256 -W
icacls $data /grant "NT AUTHORITY\NetworkService:(OI)(CI)F" /T | Out-Null
& "$pg\bin\pg_ctl.exe" register -N postgresql-x64-16 -U "NT AUTHORITY\NetworkService" -D $data -S auto
Start-Service postgresql-x64-16
```

</details>

<details>
<summary><b>Docker olmadan: API (.NET)</b></summary>

<br>

Bağlantı dizesi ve anahtarlar repoya yazılmaz; `user-secrets` ile repo dışında saklanır.

```powershell
cd api
dotnet tool restore
dotnet user-secrets set "ConnectionStrings:Default" "Host=localhost;Port=5432;Database=aiguard;Username=postgres;Password=<şifre>" --project src/AIGuard.Api
dotnet user-secrets set "Seed:DefaultPassword" "<en-az-12-karakter>" --project src/AIGuard.Api
dotnet user-secrets set "JWT_SECRET" "<en-az-32-karakter-rastgele>" --project src/AIGuard.Api

# Kanıt kareleri ve yüz vektörleri için AES-256 anahtarı (rastgele 32 bayt, Base64)
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
dotnet user-secrets set "EVIDENCE_ENCRYPTION_KEY" ([Convert]::ToBase64String($bytes)) --project src/AIGuard.Api
dotnet user-secrets set "VISION_SERVICE_KEY" "<vision ile aynı değer>" --project src/AIGuard.Api

dotnet ef database update --project src/AIGuard.Infrastructure --startup-project src/AIGuard.Api
dotnet run --project src/AIGuard.Api     # http://localhost:5080/health  ·  Swagger: /swagger
```

- **Anahtar değişirse:** Önceden şifrelenmiş yüz vektörleri ve kanıt kareleri açılamaz.
- **Görüntü servisi adresi:** `VISION_SERVICE_URL` verilmezse `http://localhost:8000` kullanılır.
- **Ortam değişkeni:** Bağlantı dizesi `ConnectionStrings__Default` ortam değişkeninden de okunur.

</details>

<details>
<summary><b>Docker olmadan: görüntü servisi (Python)</b></summary>

<br>

```bash
cd vision
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --port 8000
```

Model dosyaları repoda değildir. Üçü kaynaklarından indirilir (`scripts/download_models.py`), üçü ise orijinal ağırlıklardan ONNX'e çevrilir (`scripts/export_models.py`, ayrı bir sanal ortamda). Adımlar: [vision/README.md](vision/README.md#model-dosyaları). `VISION_SERVICE_KEY`, API'dekiyle aynı olmalıdır.

</details>

<details>
<summary><b>Docker olmadan: önyüz (React)</b></summary>

<br>

```bash
cd web
npm ci
npm run dev                     # http://localhost:5173 · /api ve /hubs → http://localhost:5080
```

</details>

<details>
<summary><b>Güvenlik ajanı</b></summary>

<br>

- **Derleme ve paketleme:** [agent/README.md](agent/README.md)
- **Aday kurulum kılavuzları:** [Windows](docs/ajan-kurulum-windows.md) · [macOS](docs/ajan-kurulum-macos.md)
- **İmza uyarısı:** Paketler kod imzalama sertifikası olmadan dağıtıldığı için Windows SmartScreen ve macOS Gatekeeper ilk açılışta uyarı verir; kılavuzlar bu adımı anlatır.

</details>

### Testler

Her çekme isteğinde GitHub Actions derlemeyi ve testleri çalıştırır; geçmeyen değişiklik birleştirilmez.

| Bölüm | Araç | Komut |
|---|---|---|
| `api` | xUnit · birim + entegrasyon | `cd api && dotnet test` |
| `web` | Vitest · ESLint · TypeScript | `cd web && npm test && npm run lint && npm run build` |
| `vision` | pytest | `cd vision && python -m pytest -q` |
| `agent` | xUnit | `cd agent && dotnet test` |
| Docker Compose | pytest | `python -m pytest tests/compose -q` |
| Yük testi | Locust | [tests/load/README.md](tests/load/README.md) |

Entegrasyon testleri Testcontainers kullanmaz; `ConnectionStrings__Default` ile verilen PostgreSQL'e bağlanır, verilmezse atlanır.

---

## Proje yapısı

```
ai-guard/
├── web/       React + TypeScript + Vite önyüz
├── api/       ASP.NET Core Web API · Api, Application, Domain, Infrastructure · EF Core · SignalR
├── vision/    Python FastAPI görüntü ve ses servisi · deney betikleri
├── agent/     .NET güvenlik ajanı · ortak çekirdek + Windows ve macOS modülleri
├── tests/     Docker Compose kural testleri ve yük testleri
├── docs/      Mimari kararlar, veri modeli, sözleşmeler, deney ve değerlendirme raporları
└── .github/   CI iş akışı ve PR şablonu
```

## Belgeler

| Belge | İçerik |
|---|---|
| [Mimari kararlar](docs/MIMARI-KARARLAR.md) | Bütün tasarım kararları, gerekçeleri ve açık konular |
| [Veri modeli](docs/er-diagram.md) | ER diyagramı ve tablolar |
| [Sözleşmeler](docs/contracts.md) | API, görüntü servisi ve ajan arasındaki JSON sözleşmeleri |
| [Güvenlik testleri](docs/y6-guvenlik-testleri.md) | OWASP Top 10, ZAP, bağımlılık ve gizli anahtar taramaları |
| [Uçtan uca denemeler](docs/entegrasyon-E5a.md) | Aday akışı (E5a) ve [olaydan karara akış (E5b)](docs/entegrasyon-E5b.md) |
| [Deney 1 yöntemi](docs/deney1/README.md) | Canlılık ölçümünün veri seti, değerlendirme biçimi ve betikleri |
| [Katkı rehberi](CONTRIBUTING.md) | Dal, commit ve PR kuralları |

---

## Katkı

1. `dev` dalından `feature/<kart-kodu>-kisa-ad` dalı açın.
2. Commit biçimi: `<tür>(<kart-kodu>): <kısa açıklama>`; tür `feat`, `fix`, `test`, `docs`, `refactor` ya da `chore`.
3. Değişiklikle birlikte testini yazın; `dev`'e PR açın.
4. PR en az bir ekip üyesince onaylanır ve CI yeşil olmadan birleştirilmez. `main` ve `dev` korumalıdır.

> [!CAUTION]
> Repoya **hiçbir zaman** gerçek gizli anahtar (`.env`, sertifika, parola), lisanslı veri seti, gönüllü kaydı, yüz fotoğrafı, ses kaydı ya da model ağırlığı eklenmez. Elle alınan veritabanı yedekleri en fazla 7 gün tutulur ve şifreli diskte saklanır.

---

## Ekip

| | Sorumluluk |
|---|---|
| **Esma İrem Öztürk** | Proje yönetimi · .NET arka uç (kimlik doğrulama, sınav ve oturum akışı) · CI ve entegrasyon · Deney 2 kayıtları ve etiketleme |
| **Ayşe Nur Kendirci** | .NET arka uç (veritabanı, risk motoru, biyometrik akış, inceleme ve raporlar, veri koruma) · Deney 3 yük testi altyapısı · teslim öncesi arka uç denetimi |
| **Yağmur Erol** | Güvenlik ajanı (Windows) · sıfır güven bileşenleri · Docker ortamı · güvenlik testleri · Deney 3 ölçümleri |
| **Şeyma Mavideniz** | React önyüz · macOS ajanı |
| **Dilan Özmen** | Görüntü ve ses işleme servisi · Deney 1 ve Deney 2 |

**Danışman:** Dr. Öğr. Üyesi Zeynep Behrin Güven Aydın

Danışmanımıza, görüşleriyle katkıda bulunan jüri üyelerine ve deneylere gönüllü olarak katılan herkese teşekkür ederiz.

## Lisans notları

Proje Doğuş Üniversitesi YM 491 dersi kapsamında akademik amaçla geliştirilmiştir. Kullanılan bazı bileşenlerin kendi lisans koşulları vardır:

| Bileşen | Lisans |
|---|---|
| YOLO11n (Ultralytics) | **AGPL-3.0** (ağırlıklar dahil) |
| ArcFace (InsightFace) | Yalnızca **ticari olmayan araştırma** |
| MediaPipe Face Landmarker | Apache-2.0 |
| Silent-Face-Anti-Spoofing (MiniFASNet) | Apache-2.0 (depo; ağırlıklar için ayrı lisans belirtilmemiş) |
| Silero VAD | MIT |

Modellerin kaynakları ve lisansları: [docs/MIMARI-KARARLAR.md](docs/MIMARI-KARARLAR.md) (K-28) ve [vision/README.md](vision/README.md#model-dosyaları).

<p align="center"><sub>Doğuş Üniversitesi · Mühendislik Fakültesi · Yazılım Mühendisliği Bölümü · İstanbul, 2026</sub></p>
