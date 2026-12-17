# Deney 2: sınav sırası kamera ve ses olaylarının doğruluğu

Kart: **D3** (gönüllü kayıtları; bu klasör kayıt aracı ve belgeler). Kayıtları kullanan kartlar: **E7** (etiketleme),
**D7** (analiz). Kararlar: [MIMARI-KARARLAR](../MIMARI-KARARLAR.md) K-56 (kayıt), K-57 (ikinci etiketleme), K-59
(paylaşılan etiketleme ve etiketleme aracı), K-61 (analiz). Olay kuralları:
[contracts.md](../contracts.md) 5. ve 6. bölüm, K-45, K-52.

**H2:** "Yüz yok", "birden fazla yüz", "telefon görünür" ve "konuşma" (normal ses düzeyi) olaylarında duyarlılık
(recall) 0,85'in, en az 5 saniye süren bakış sapmasında 0,75'in üzerindedir; kopya içermeyen oturumlarda yanlış alarm
sayısı saatte 2'nin altındadır. Fısıltı ayrıca raporlanır. (Kaynak: Proje Öneri Formu, Bölüm 1.1)

## Belgeler

| Belge | Kimin için |
|---|---|
| [aydinlatma-ve-riza-v1.md](aydinlatma-ve-riza-v1.md) | Gönüllü. Kayıt aracı bu metni ekranda gösterir; sürümü ve onay zamanı kaydedilir |
| [kayit-protokolu.md](kayit-protokolu.md) | Operatör (kaydı yapan ekip üyesi): hazırlıktan dosyaların şifreli diske taşınmasına |
| [etiketleme-yonergesi.md](etiketleme-yonergesi.md) | Etiketleyen (kayıtçı ve ikinci etiketleyen; E7, D7): kim etiketler, olay başlangıç ve bitişleri, araç, CSV biçimi |

Kod: `vision/deney2/` (`record_session.py` kayıt, `check_recording.py` kayıt kontrolü, `scenario.py` ve
`senaryo_A.csv` / `senaryo_B.csv` çizelgeler, `label_session.py` etiketleme aracı, `compare_labels.py` iki
etiketleyenin karşılaştırması; D7 analizi: `analyze.py`, `measure.py`, `replay.py`, `evaluate.py`, `report.py` ve
`api/tools/AIGuard.Deney2Replay`). Testler `vision/tests/test_deney2_*.py` ve `api/tests/AIGuard.UnitTests/Deney2`,
CI'daki vision ve api işlerinde çalışır.

## Tasarım

- **En az 50 gönüllü.** Her gönüllüyle bir **senaryolu** (7 dk) ve bir **temiz** (5 dk) oturum; toplam ~10 saat kayıt.
  Gönüllü sayısı ve oturum süreleri danışmanca onaylandı (1 Aralık 2026 toplantısı). Kayıtlar ekip üyelerine
  dağıtılarak, herkesin kendi bilgisayarında yapılır (Windows ya da macOS).
- **Gönüllü kayıtları yalnızca Deney 2 içindir.** Deney 3'te (A6) gönüllü videoları değil, ekip üyelerinin kendi
  videoları kullanılır (danışman onayı, 1 Aralık 2026).
- **Etik kurul gerekmiyor** (danışman kararı). Gönüllüden ekranda KVKK aydınlatma metni ve açık rıza alınır.
  **18 yaşından küçük gönüllü alınmaz** (rıza ekranında yaş beyanı kutusu).
- **Senaryo olayları** (her biri iki kez): `FACE_MISSING`, `MULTIPLE_FACES`, `GAZE_AWAY`, `PHONE`, `SPEECH` ve
  `SPEECH_WHISPER`. `SPEECH_WHISPER` sistemde olay türü değil; SPEECH'in fısıltıyı yakalayıp yakalamadığını ölçmek için
  senaryo etiketi.
- **Süreler:** `GAZE_AWAY` 10 sn, diğerleri 8 sn; olaylar arasında 24 sn temiz ara (kural: en az 20 sn); ilk olaydan
  önce 30 sn, son olaydan sonra 26 sn temiz süre.
- **İki sıra:** A ve B. B, A'nın tersi; her olay türünün iki sıradaki ortalama konumu eşit (sıra etkisi dengelenir).
  **Tek kimlik A, çift kimlik B** (P01 → A, P02 → B); araç uymayanı reddeder.
- Bakışın bir tekrarı **yana** (~45°, yaw eşiği 30°), biri **aşağı** (pitch eşiği 20°). Konuşma ve fısıltıda gönüllü
  ekrandaki sınav içerikli bir cümleyi okur (kesintisiz ve gönüllüler arasında tutarlı konuşma).
- **Temiz oturum:** olay yok. Ekranda sınav çözer gibi zihinden cevaplanacak sorular. Temiz oturumlar saatlik yanlış
  alarm için; onlar da etiketlenir (gönüllü kendiliğinden konuşursa bu gerçek olaydır).
- **Etiketleme (K-59):** her oturumu kaydeden kişi (kayıtçı) etiketler. Önce dört kayıtçı aynı iki ayar oturumunu
  etiketleyip karşılaştırır; ayar oturumları dışındaki oturumların %30'u çapraz olarak ikinci kez etiketlenir
  (ikinci etiketleyen kayıtçı olamaz). Etiketler videolarla aynı şifreli kasada Dilan'a teslim edilir. Ayrıntı:
  [etiketleme yönergesi](etiketleme-yonergesi.md).

### Çizelgeler (saniye; yönerge metinleri CSV'lerde)

| # | Senaryo A | Başlangıç–bitiş | Senaryo B | Başlangıç–bitiş |
|---|---|---|---|---|
| 1 | FACE_MISSING | 30–38 | GAZE_AWAY (aşağı) | 30–40 |
| 2 | SPEECH (cümle 1) | 62–70 | SPEECH (cümle 2) | 64–72 |
| 3 | GAZE_AWAY (yana) | 94–104 | FACE_MISSING | 96–104 |
| 4 | SPEECH_WHISPER (fısıltı 1) | 128–136 | MULTIPLE_FACES | 128–136 |
| 5 | PHONE | 160–168 | PHONE | 160–168 |
| 6 | MULTIPLE_FACES | 192–200 | SPEECH_WHISPER (fısıltı 2) | 192–200 |
| 7 | SPEECH_WHISPER (fısıltı 2) | 224–232 | MULTIPLE_FACES | 224–232 |
| 8 | PHONE | 256–264 | PHONE | 256–264 |
| 9 | MULTIPLE_FACES | 288–296 | SPEECH_WHISPER (fısıltı 1) | 288–296 |
| 10 | FACE_MISSING | 320–328 | GAZE_AWAY (yana) | 320–330 |
| 11 | SPEECH (cümle 2) | 352–360 | SPEECH (cümle 1) | 354–362 |
| 12 | GAZE_AWAY (aşağı) | 384–394 | FACE_MISSING | 386–394 |

Çizelgeler elle değiştirilmez: `vision/deney2/scenario.py` kuralları ve sırayı tutar,
`python -m deney2.scenario` CSV'leri üretir; testler kuralları (sayı, süre, ara, toplam 420 sn, ters sıra) ve
repodaki CSV'nin üretilenle aynı olduğunu doğrular. Araç her olaydan 3 sn önce sarı "Hazırlan", başlangıçta kırmızı
"ŞİMDİ" ve geri sayım, bitişte "Bitti" gösterir.

### Sistem eşikleriyle tutarlılık

| Olay | Sistem kuralı (contracts.md) | Senaryo | Not |
|---|---|---|---|
| FACE_MISSING | Art arda 3 ölçüm (saniyede 1 kare) | 8 sn | Başlangıç ilk kayba geri tarihleniyor |
| GAZE_AWAY | Art arda 5 ölçüm; seriye giren 1–2 yüz kaybı sayılmaz | 10 sn | Tepki gecikmesi (~1 sn) ve tekil yüz kayıpları için pay |
| MULTIPLE_FACES | `faceCount ≥ 2` | 8 sn | İkinci kişi operatör |
| PHONE | Telefon 3 sn'de bir kontrol ediliyor | 8 sn | Sistem başlangıcı 3–4 sn geç kalabilir; D7 eşleştirmesi örtüşmeyle |
| SPEECH | Art arda 2 parça (~1 sn'lik) | 8 sn | ≥ 1 sn duraklama bölümü böler; D7 notu |
| Hepsi | Kesilme 10 sn, ses boşluğu 10 sn | Kare ve ses olaylar sırasında da akıyor | 20 sn ara > PHONE kapanış gecikmesi (≤ 3 sn) + 2 × 2 sn tolerans |

## Dosyalar ve adlar

Gönüllü kimliği **P01–P99**; dosya adlarında ad yok. Oturum kimliği (`session_id`): `P07_senaryolu_A`, `P08_temiz`.

| Dosya | İçerik |
|---|---|
| `P07_senaryolu_A.mkv` | 640×480 30 fps H.264 video + aygıtın verdiği PCM ses (tek dosya) |
| `P07_senaryolu_A_zaman.csv` | Aracın yazdığı çizelge: `session_id,event_type,start_sec,end_sec`; yönergelerin gerçek gösterim zamanları (taslak) |
| `P07_senaryolu_A_meta.json` | Rıza metni sürümü, sha256'sı ve onay zamanı (ad yok), aygıtlar, kare ve ses istatistikleri |
| `P07_senaryolu_A_etiket_1.csv`, `_etiket_2.csv` | Birinci etiketleyenin (kayıtçı) ve ikinci etiketleyenin bağımsız dosyası (E7, K-59) |
| `P07_senaryolu_A_etiket_1_notlar.txt`, `_etiket_2_notlar.txt` | Etiketleyen başına notlar: araçtaki "olay olmadı" satırları ve elle notlar |
| `P07_senaryolu_A_etiket.csv` | Etiketleyenin videodan çıkardığı yer gerçeği (aynı sütunlar); iki kişi etiketlediyse uzlaşmadan sonraki dosya. D7 bunu kullanır |
| `etiketleyenler.csv` (kasada tek dosya) | `session_id,kayitci,etiketleyen_1,etiketleyen_2`: kim hangi oturumu etiketledi (adlar dosya adlarına girmez) |

Zaman sıfırı videonun başı (oynatıcıdaki 00:00). Bütün dosyalar şifreli diskte (VeraCrypt) durur, ekip dışına çıkmaz,
repoya girmez (`.gitignore`: `P[0-9][0-9]_*`, `*.mkv`, `*.hc`). Araç repo içine yazmayı reddeder.

## D7'ye notlar (onaylı)

1. **Eşleştirme aralık örtüşmesiyle:** etiket iki yana 2 sn genişletilir; sistem olayının aralığı bu genişletilmiş
   aralıkla örtüşüyorsa eşleşme. Yalnızca başlangıç anı karşılaştırılırsa PHONE (3 sn'lik kontrol aralığı) kaçırılmış
   sayılır.
2. **Aynı etiketle örtüşen birden fazla SPEECH bölümü** yanlış alarm sayılmaz (konuşmadaki ≥ 1 sn duraklama bölümü
   böler); etiket bir kez yakalanmış sayılır.
3. **Yer gerçeği videodan etiketleme** (E7). Aracın `_zaman.csv`'si yönergenin gösterildiği anı tutar, taslaktır;
   gönüllünün tepkisi ~1 sn sonra gelir (deneme kaydında el çırpma yönergeden 0,8–1,2 sn sonra). Etiket ile taslak
   arasında 2 sn'den büyük fark varsa etiket yeniden kontrol edilir.
4. **Olay türü başına recall** senaryolu oturumlardan; **saatlik yanlış alarm** temiz oturumlardan (50 × 5 dk ≈ 4,2
   saat; tek bir yanlış alarm ≈ 0,24/saat). Temiz oturumdaki etiketli gerçek olaylar yanlış alarm sayılmaz.
5. **Fısıltı ayrı raporlanır:** `SPEECH_WHISPER` etiketleri sistemin `SPEECH` olaylarıyla eşleştirilir.
6. **Kesinlik ve F1:** öneri formu Deney 2 için olay düzeyinde kesinlik (precision) ve F1'i de istiyor; olay türü
   başına recall'un yanında raporlanır.
7. Videolar sisteme yalnızca `face`, `pose`, `phone` görevleriyle gönderilir; `identity` yok (yüz tanıma şablonu
   çıkarılmaz, rıza metni). Baş dönükken `GAZE_AWAY`/`FACE_MISSING` karışması ve yüze yakın telefon ayrıca raporlanır
   (K-28, K-45).

## Analiz (D7)

Kayıtlar gerçek sistemden geçirilir ve sistemin olayları etiketlerle karşılaştırılır (K-61). Sonuçların toplu tablosu:
[sonuclar.md](sonuclar.md) (analiz çalıştırılınca üretilir; P kodu içermez).

**Bir kez:** .NET 8 SDK (`winget install Microsoft.DotNet.SDK.8`), `vision/.venv`'de `requirements.txt` ve
`requirements-deney.txt`, model dosyaları (`scripts/download_models.py`).

```powershell
cd vision
.venv\Scripts\python -m deney2.analyze --root T:\deney2
.venv\Scripts\python -m deney2.analyze --root T:\deney2 --exclude P08_temiz --exclude-reason "gönüllü sürekli başını eğdi"
.venv\Scripts\python -m deney2.analyze --root T:\deney2 --md ..\docs\deney2\sonuclar.md
```

1. **Oturumlar:** yalnızca `--root` klasörünün kendisindeki `<session_id>.mkv` dosyaları; `ayar\`, `hatali\` gibi alt
   klasörlere girilmez. Aynı oturum iki kez bulunursa (ör. aynı gönüllünün hem A hem B kaydı) komut durur.
2. **Etiket:** `<session_id>_etiket.csv`, yoksa `_etiket_1.csv`. Etiketi olmayan oturum atlanır ve "etiketsiz"
   listelenir; `_etiket_2.csv` var ama `_etiket.csv` yoksa "uzlaşma bekleyen" listelenir. Komut durmaz.
3. **Ölçüm:** tarayıcıdaki gibi saniyede bir kare (JPEG 0,8) ve 1 sn'lik WebM/Opus ses parçası; servisin fonksiyonları
   (`face`, `pose`, `phone`; `identity` yok). Sonuç `<session_id>_olcum.jsonl` (yalnızca sayılar). Gönüllü başına
   ~1–1,5 dk, 50 gönüllüde ilk çalıştırma ~1–1,5 saat; ilerleme ve kalan süre ekranda. Bitmiş ölçümler yeniden
   yapılmaz; eşik, model ya da video değiştiyse `--yeniden-olc` gerekir.
4. **Olaylar:** API'nin C# kuralları (`AIGuard.Deney2Replay`, veritabanı gerekmez): `<session_id>_sistem.csv`, etiketle
   aynı biçim.
5. **Rapor:** ekrana ve `--root`'a `deney2_analiz.md` (toplu tablo + oturum tablosu, kaçırma ve yanlış alarmların
   zamanları) ve `deney2_analiz_oturumlar.csv`. `--md` yalnızca toplu tabloyu yazar; repo içinde yalnızca
   `docs/deney2/sonuclar.md` kabul edilir.

Sayım kuralları "D7'ye notlar"daki gibi; ayrıca:

- **Fısıltı:** sistemin SPEECH olayları önce SPEECH etiketleriyle, artanlar SPEECH_WHISPER etiketleriyle eşleştirilir.
  Fısıltıyı yakalayan SPEECH olayı yanlış alarm değildir ama H2'nin SPEECH recall'una girmez; fısıltı ayrı satırda.
- **Bölünme:** ana sonuçlarda yalnızca SPEECH'te (not 2); bütün türlere uygulanmış hâli duyarlılık tablosunda.
- **H2'de GAZE_AWAY** yalnızca en az 5 sn süren etiketlerle; bütün GAZE_AWAY etiketleri ayrı satırda.
- **Güven aralıkları:** oranlarda Wilson %95; saatlik yanlış alarmda Poisson kesin %95.
- **Tür karışması** tablosu: bir etiketle örtüşen başka türden sistem olayları (not 7: bakış/yüz kaybı, yüze yakın
  telefon).

## Kapsam dışı

**Deney 1 (D6) saldırı videoları** gönüllülerin bir alt kümesinden **ayrı onay ve ayrı seansla** çekilir; bu klasörün
araç ve protokolü onları kapsamaz.
