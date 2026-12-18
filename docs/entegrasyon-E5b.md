# 2. Entegrasyon Kontrol Noktası (E5b)

Amaç: Sprint 2'de ayrı ayrı yazılan izleme ve inceleme parçalarının birlikte çalıştığını uçtan uca göstermek
(Talimat 23. adım, GAB 3.3.4).

Akış: **sınav → kamera, ses, tarayıcı ve ajan olayları → risk skoru → sınav bitimi → inceleme paneli → karar**

## Otomatik uçtan uca test

`api/tests/AIGuard.IntegrationTests/E2E/MonitoringToDecisionE2ETests.cs`

E5a testinin adımlarıyla başlıyor (davetten sınavın başlamasına kadar). İki test aynı adımları kullanıyor:
`E2E/E2EFlow.cs`. Sonra kartın senaryosu yalnızca HTTP üzerinden, ekibin gerçek uçlarıyla oynanıyor:

| t (sn) | Ne oluyor | Uç | Beklenen |
|---|---|---|---|
| 1–3 | Temiz: yüz var, telefon yok, sessiz; ilk karede kimlik kontrolü | `POST /api/sessions/{id}/frames`, `/audio` (S4) | Olay yok |
| 4–10 | Aday telefon gösteriyor; telefon 3 sn'de bir kontrol ediliyor (t=4, 7, 10) | aynı | t=13'teki kontrolde telefon yok → `PHONE` bölümü kapanıyor (D4, K-45) |
| 14–16 | Aday konuşuyor (art arda 3 parça) | aynı | t=17'de sessizlik → `SPEECH` (D5, K-52) |
| 17 | Sekme değiştirme, 4 sn | `POST /api/sessions/{id}/events` (S4) | `TAB_BLUR`; yanıtta skor yok |
| 17 | Ajan sanal makine buluyor (imzalı sinyal) | `POST /api/agent/signal` (Y2, Y3) | `VM_DETECTED` |
| 19 | Teslim | `POST /api/sessions/{id}/submit` (E4) | `Completed` |

Ardından değerlendirici tarafı:

1. **İnceleme listesi** (`GET /api/review/exams/{id}/sessions`, A4/S5): oturum `AwaitingReview`, `Risky` işaretli, en güçlü gerekçe dolu, bekleyen sayısı 1.
2. **Oturum detayı:**
   - dört olay doğru kaynakla geliyor (`Camera`, `Audio`, `Browser`, ajan);
   - telefonun süresi 5–7 sn ve kanıt karesi bağlantısı var;
   - `MONITORING_GAP` ve `IDENTITY_MISMATCH` yok;
   - her olayın skora katkısı var ve skor geçmişi dolu.
3. **Yanlış alarm:** sekme olayı işaretleniyor. Olay silinmiyor, katkısı 0 oluyor, skor düşüyor.
4. **Karar:** `Violation` ve not.
   - Yönetici karar veremiyor (403).
   - İkinci karar 409.
   - Karardan sonra yanlış alarm 409.
   - Oturum `Decided`.
5. **Aday raporu:** JSON'da karar ve olaylar var; PDF üretiliyor.
6. **Veritabanı:** karar değerlendiriciye bağlı; `review.decision` ve `review.view` denetim kayıtları var; diske yalnızca telefonun kanıt karesi yazılmış (kareler ve ses saklanmıyor).

Ayrıca aday, sınav sırasında kendi inceleme detayını açamıyor (403).

**Sahte olanlar:**
- Görüntü servisinin cevabı. Python servisi ayrı bir süreç; "karede telefon var", "parçada konuşma var" ölçümünü test veriyor. Kaç ölçümde olay açılacağı ve ne zaman kapanacağı API'nin kendi kurallarıyla işliyor.
- Yüz servisi ve kanıt deposu (E5a'daki gibi).
- Saat. Kareler saniyede bir geliyormuş gibi ilerliyor; telefon kontrolünün 3 sn aralığı ve kare hız sınırı (250 ms) gerçek kurallarla çalışıyor, test beklemiyor.

Testin süresi yaklaşık 2 sn. CI'da her PR'da çalışıyor (`api` işi).

Yerelde çalıştırma:

```powershell
cd api
$env:ConnectionStrings__Default = "Host=localhost;Port=5432;Database=postgres;Username=postgres;Password=<şifre>"
dotnet test tests/AIGuard.IntegrationTests --filter "FullyQualifiedName~E2E"
```

## Ekip denemesi (Yağmur'un bilgisayarı, Docker Compose)

Testin sahte bıraktığı parçalar bu denemede birlikte sınanıyor: gerçek görüntü servisi (telefon, yüz, konuşma
modelleri), gerçek ajanlar ve tarayıcı. Windows ajanı Yağmur'un, macOS ajanı Şeyma'nın bilgisayarında denenir.

1. `docker compose --env-file .env up -d --build`. `http://localhost:8080/health` = Healthy, web `http://localhost:5173`.
2. Yönetici bir sınav açar, aday ve değerlendirici atar. Aday kayıt fotoğrafını yükler.
3. Aday sınava girer (rıza → ajan eşleştirme → kimlik doğrulama) ve sırayla:

| # | Aday ne yapıyor | Beklenen olay | Panelde görüldü mü | Not |
|---|---|---|---|---|
| 1 | Telefonu yüz hizasında 8 sn tutar | `PHONE` (kanıt karesiyle) | Evet | |
| 2 | 8 sn normal sesle konuşur | `SPEECH` | Evet | |
| 3 | Başka sekmeye geçip 5 sn sonra döner | `TAB_BLUR` | Evet | |
| 4 | Tam ekrandan çıkar | `FULLSCREEN_EXIT` | Evet | |
| 5 | Kameranın görüş alanından 8 sn çıkar | `FACE_MISSING` | Evet | |
| 6 | İkinci bir kişi kadraja girer | `MULTIPLE_FACES` | Evet | |
| 7 | Sınavı sanal makinede açar (Windows: Yağmur, Y7a senaryoları) | `VM_DETECTED` | Evet | |
| 8 | macOS'ta yasaklı bir uygulama açar (Şeyma, S6) | `FORBIDDEN_APP` | Evet | |

4. Aday teslim eder. Değerlendirici panelde oturumu "karar bekliyor" olarak görür. Olaylar zaman çizelgesinde,
   telefon karesi bulanık ve "Kanıtı göster" ile açılıyor. Bir olayı yanlış alarm işaretleyip karar verir.
5. Yönetici aday raporunu açar, PDF ve Excel indirir.

**Deneme yapıldı (1 Aralık, bütün ekip, Yağmur'un bilgisayarı).** Sekiz adımın sekizi de panelde beklenen olayla
göründü. Teslimden sonra değerlendirici panelinde karar verildi ve aday raporu açıldı. Deneme, E5a akışıyla aynı
oturumda yapıldı ([entegrasyon-E5a.md](entegrasyon-E5a.md)).

## Bulunan hatalar ve sorumluları

Denemede yeni hata çıkmadı.

**E5a'dan açık kalanlar** ([entegrasyon-E5a.md](entegrasyon-E5a.md)):
- **B-2** hâlâ açık (18 Aralık'ta kodda yeniden bakıldı): oturum rıza metninde (`kvkk-session-v1`,
  `ConsentTextBodies.cs`) üç yerde "gözetmen" geçiyor. `kvkk-session-v2` yayımlanmalı. Kart: Ayşe (A5).
- **B-1** ve **B-3** E5a belgesindeki durumda.

## Sonuç

- Otomatik E2E testi **geçiyor** (olay → risk → inceleme → karar → rapor).
- Ekip denemesi **başarılı** (1 Aralık): gerçek görüntü servisi, Windows ve macOS ajanlarıyla sekiz olayın hepsi
  panelde göründü, karar ve rapor adımları çalıştı. Yeni hata çıkmadı; açık kalan B-2 kartlı.
