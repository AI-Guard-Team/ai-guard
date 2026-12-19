# Deney 1: canlılık tespiti (H1)

Kart: **D6**. Kod: `vision/deney1/` (`celeba_spoof.py`, `score_images.py`, `report.py`, `metrics.py`; indirme için
`celeba_zip.py`). Testler:
`vision/tests/test_deney1_*.py` (sentetik veri, CI'daki vision işinde çalışır). Karar:
**[K-58](../MIMARI-KARARLAR.md)**. İlgili kararlar: [K-28](../MIMARI-KARARLAR.md) (model ve ön işleme), [K-29](../MIMARI-KARARLAR.md)
(doğrulama kuralları ve eşikler), [K-56](../MIMARI-KARARLAR.md) (Deney 2 kayıt aracı).

**H1** (Proje Öneri Formu, Bölüm 1.1):

> H1: Normal iç mekân aydınlatmasında canlılık tespitinin ortalama sınıflandırma hata oranı (ACER) %10'un
> altındadır; düşük ışıkta hata oranı anlamlı biçimde artar.

İki kaynak var ve sonuçları **ayrı** raporlanır:

1. **CelebA-Spoof test alt kümesi** (görüntü düzeyi). `vision/deney1/` betikleri; sonuçlar
   [sonuc-celeba-spoof.md](sonuc-celeba-spoof.md).
2. **Ekip saldırı kayıtları** (video düzeyi). Yapılmadı; gelecek çalışma (aşağıda "Gelecek çalışma").

## Değerlendirilen sistem

Servisin canlılık yolu, değiştirilmeden ve eşik değiştirilmeden:

- Model: Silent-Face-Anti-Spoofing, MiniFASNetV2 (ölçek 2.7) + MiniFASNetV1SE (ölçek 4.0), ONNX.
- Yüz: MediaPipe Face Landmarker; tek yüz varsa en büyük yüzün kutusu.
- Kırpma ve ön işleme orijinal `test.py` ile aynı (K-28). Skor iki modelin softmax ortalamasında gerçek yüz
  sınıfının payı, 0–1 aralığına kırpılır.
- **Eşik:** `vision/config.yaml` → `verify.liveness_threshold` (şu an 0,5). Betikte sabit sayı yok; eşik CSV'nin her
  satırına yazılır ve rapor tek eşik olduğunu kontrol eder. Bu kart eşiği değiştirmez.

`score_images.py` servisin fonksiyonlarını (`app.images.decode_bytes`, `models.face.predict`,
`models.liveness.predict`) aynı süreçte, `face_service.verify` ile aynı sırada çağırır. Uç (`/internal/face/verify`)
kullanılmıyor, çünkü uç 3–5 kare ve referans vektörü istiyor ve sınıf olasılıklarını döndürmüyor (K-29, `test.py`
argmax kararı da raporlanacak). **Eşdeğerlik testi** (`test_deney1_score.py`): aynı görüntüde betiğin durumu, skoru ve
canlılık kararı tek karelik `face_service.verify` ile birebir aynı (eşiğin iki yanı ve tam eşik değeri dahil).

### Yüzü bulunamayan görüntüler

Her görüntüye servisin sırasıyla bir durum yazılır:

| Durum | Ne zaman | Servisteki karşılığı |
|---|---|---|
| `VALIDATION_ERROR` | Dosya servisin kare sınırını aşıyor: base64 uzunluğu 1 398 104 karakterden (1 MiB'ın karşılığı) fazla. Görüntü çözülmez | `/internal/face/verify` şemada 422 `VALIDATION_ERROR` döner, hiçbir model çalışmaz. Durumun adı servisin hata koduyla aynı. Kural base64 uzunluğuyla işlediği için 1 MiB'ı 1–2 bayt aşan dosya servisten geçer, betikten de geçer; api kareyi bayta göre daha önce reddeder |
| `INVALID_IMAGE` | Çözülemiyor ya da kenarı 6000 px'ten büyük | 422 `INVALID_IMAGE` |
| `NO_FACE` | Yüz yok | `reason: NO_FACE` |
| `MULTIPLE_FACES` | Birden fazla yüz | `reason: MULTIPLE_FACES` (servis reddeder) |
| `OK` | Tek yüz; skor ve sınıf olasılıkları yazılır | Skor `livenessScore` ile aynı |

| Değerlendirme | Pay ve payda | Neden |
|---|---|---|
| **ISO tarzı (birincil)** | APCER ve BPCER yalnızca `OK` görüntülerde. Yakalanamayan oranı (FTA) ayrı tabloda, sınıf ve tür başına | ISO/IEC 30107-3'teki gibi: sınıflandırıcının hatası ile yüz bulucunun hatası ayrı |
| **Sistem düzeyi (ikincil)** | Bütün görüntüler. `OK` dışındaki durumlar "geçmedi": saldırıda doğru ret, canlıda hatalı ret | Adayın gerçekte yaşadığı sonuç |

## CelebA-Spoof

### Kaynak ve kullanım koşulları

- Resmî kaynak: <https://github.com/ZhangYuanhan-AI/CelebA-Spoof> (README'deki Google Drive ya da Baidu bağlantısı).
  **Yalnızca bu kaynak kullanılır**; Kaggle, Hugging Face ve benzeri kopyalar kullanılmaz (kaynakları belirsiz,
  lisans yeniden dağıtımı yasaklıyor, bazıları kırpılmış).
- Lisans (README, "Dataset Agreement"): yalnızca **ticari olmayan araştırma**. Görüntüler ve türetilen veri ticari
  amaçla kullanılamaz. Veri setinin hiçbir parçası kopyalanıp yayımlanamaz veya dağıtılamaz; aynı kurumda tek bir yerde
  iç kullanım için kopya serbest. Raporda veri setine atıf yapılır.
- README'de kayıt formu ya da e-postayla başvuru adımı yok. Drive'da ek bir onay istenip istenmediği indirirken
  görülecek (**doğrulanmalı**).
- Veri seti, skor CSV'leri ve görüntüler **repoya girmez**. `score_images.py` repo içine yazmayı reddeder. Repoya
  yalnızca toplu sonuç tablosu (Markdown) girer.

### Ne var (README ve resmî kod)

- 625.537 görüntü, 10.177 kişi. Toplam boyut README'de verilmiyor; resmî Drive klasöründe arşiv 74 parça, ~73 GB
  (aşağıdaki tablo). Üçüncü taraf kopyalar ~77–78 GB gösteriyor.
- Test alt kümesi (intra-test): 67.170 görüntü (resmî arşivin merkezî dizininden, `celeba_zip plan`). Açılmış
  boyutu ~29 GiB; üçüncü taraf bir kopyanın gösterdiği ~5 GB tutmuyor.
- Etiketler `metas/intra_test/test_label.json` dosyasında. Anahtar görüntünün köke göre yolu, değer 44 elemanlı
  liste: `[0:40]` yüz öznitelikleri, `[40]` saldırı türü, `[41]` ışık, `[42]` ortam, `[43]` canlı (0) / sahte (1).
  Kod 43. indeksi doğruluyor ("43 is the index of Live/Spoof label").
- Her görüntünün yanında `<ad>_BB.txt` (yüz kutusu, 224×224 çerçevesinde) var. Kullanılmıyor: kutuyu servisteki gibi
  MediaPipe buluyor (karar 3, `_BB.txt` ile ek analiz yok).

### İndirme planı

Hedef klasör **`C:\datasets\celeba-spoof`**: repo dışında, OneDrive ile eşitlenmeyen bir yerde. Betikler bu klasörü
`--root` ile alır. Parçalar için `C:\datasets\celeba-zip\`, skor CSV'leri için `C:\datasets\d6\`. Tam arşiv (~73 GB)
indirmeyi yapacak bilgisayarın boş alanına (C:'de ~20 GB) sığmaz: yalnızca test kısmının bulunduğu parçalar
indirilir (2. adım).

1. **Dosya listesi** (resmî Drive klasörü, tarayıcıdaki gösterim):

   | Dosya | Boyut | İçerik |
   |---|---|---|
   | `CelebA_Spoof.zip.001` … `CelebA_Spoof.zip.073` | her biri "1.000 MB" | Tek bir zip arşivinin eşit boyutlu parçaları (7-Zip tarzı düz bölme: parçalar art arda eklenince zip dosyasının kendisi oluşur). Kesin bayt değerini `celeba_zip plan` arşivden hesaplar |
   | `CelebA_Spoof.zip.074` | 432,4 MB | Son parça: EOCD, ZIP64 kayıtları ve merkezî dizin burada |
   | Toplam | ~73 GB | 74 parça |

2. **Yalnızca gereken parçaları indir ve testi çıkar** (`vision/deney1/celeba_zip.py`, 7-Zip gerekmez). Arşivden
   yalnızca `<kök>/Data/test/` ve `<kök>/metas/intra_test/` çıkarılır; kök klasörün adı (ör. `CelebA_Spoof`) arşivden
   okunur ve çıktıda atılır, yani yapı `score_images`'ın beklediği gibi olur (`<out>\Data\test\…`,
   `<out>\metas\intra_test\test_label.json`).

   ```powershell
   cd vision
   # a) Yalnızca son parçayı (.074) C:\datasets\celeba-zip\ klasörüne indir, sonra:
   .venv\Scripts\python -m deney1.celeba_zip plan --last C:\datasets\celeba-zip\CelebA_Spoof.zip.074 --parts 74
   # b) Çıktıdaki "İndirilmesi gereken" parçaları aynı klasöre indir; plan'ı yeniden çalıştırınca hepsi "Hazır" görünmeli.
   # c) Çıkar:
   .venv\Scripts\python -m deney1.celeba_zip extract --parts-dir C:\datasets\celeba-zip `
       --last C:\datasets\celeba-zip\CelebA_Spoof.zip.074 --out C:\datasets\celeba-spoof
   ```

   - `plan` yalnızca son parçayı okur. Parça boyutunu arşivin kendisinden hesaplar (son parçanın arşivdeki başlangıcı
     / 73) ve tam bölünmezse durur; `--part-size` verilirse hesapla karşılaştırır. Yazdıkları: kök klasör, istenen
     girdilerin sayısı ve açılmış boyutu, gereken parçaların numaraları, indirilecek toplam boyut. Merkezî dizin son
     parçaya sığmıyorsa bunu söyler ve gereken önceki parçaları adıyla ister.
   - Bir girdinin kapladığı aralık, yerel başlığından bir sonraki girdinin yerel başlığına kadar; bu yüzden aralığın
     başka parçaya taştığı girdiler de doğru hesaplanır.
   - **Gerçek arşivde `plan` çıktısı (18.12.2026):** test kısmı 1–30 numaralı parçalara aşağı yukarı eşit dağılmış
     (parça başına ~2.200 görüntü, toplam 67.170 görüntü, ~29 GiB); `metas/intra_test/` son parçada (074).
   - `extract` önce bütün gereken parçaların var olduğunu ve boyutlarının doğru olduğunu denetler (yarım indirilmiş
     parça da yakalanır); biri eksikse adını yazar ve hiçbir şey yazmadan durur. Stored ve deflate desteklenir, başka
     yöntem anlamlı bir hatayla reddedilir. Her dosyanın CRC32'si doğrulanır.
   - **Parçaların bir kısmıyla çalışmak:** `extract … --available-only` eksik parçada durmaz; yalnızca bayt aralığı
     tamamen eldeki parçalarda kalan girdileri çıkarır (sınıra taşan girdi, öbür parça yoksa atlanır). Çıkarılan ve
     atlanan görüntü sayısını ve kullanılan parçaları yazar; `test_label.json` atlanırsa uyarır (074 her zaman
     gerekli). Sonra skorlama `score_images --only-present` ile yapılır (aşağıda "Çalıştırma"). Eksik parçalar
     sonradan indirilip aynı komut yeniden çalıştırılınca yalnızca yeni girdiler çıkarılır.
   - **Yarıda kalırsa** (Ctrl+C, kapanma) aynı komut yeniden çalıştırılır: dosya önce geçici adla
     (`….celeba_zip.tmp`) yazılır ve ancak CRC'si doğrulanınca asıl adına taşınır; tamamlanmış dosyalar atlanır.
   - **Güvenlik:** arşiv güvenilmeyen veri. İstenen öneklerdeki adlar denetlenir: `..`, mutlak yol, sürücü harfi ve
     `:`, ters bölü hileleri, Windows'a ayrılmış adlar ve sembolik bağlar reddedilir; biri bile varsa çıkarma
     başlamaz. Arşivin geri kalanındaki güvensiz adlar diske yazılmadığı için yalnızca `plan` çıktısında uyarı
     olarak sayılır. Yalnızca `--out` altına düz dosya yazılır (bağlantı noktasıyla dışarı çıkma da yakalanır);
     `--out` repo içinde ya da parça klasörüyle iç içe olamaz.
   - Çıkarma bitince parçalar silinebilir. Çıkarılan dosyalar da güvenilmeyen veri: içlerinden betik çalıştırılmaz.
   - Harici disk varsa bütün parçaları indirip 7-Zip ile ilk parçadan seçerek çıkarmak da mümkün
     (`7z x …\CelebA_Spoof.zip.001 -oC:\datasets\celeba-spoof "<kök>\Data\test\*" "<kök>\metas\intra_test\*"`);
     bu durumda kök klasör çıktıda kalır, `--root` ona göre verilir.
3. **Doğrula.** `python -m deney1.score_images --root C:\datasets\celeba-spoof --summary` model yüklemeden toplam
   sayıyı, tür × ışık ve tür × ortam sayılarını yazar. Sonuç bu belgeye işlenir ve aşağıdaki "Doğrulanacaklar"
   listesi kapatılır.

### Saldırı türlerinin kartla eşleştirmesi

| Kartın grubu | CelebA-Spoof türü (kod) | APCER_max'a giriyor mu |
|---|---|---|
| Basılı fotoğraf | Photo (1), Poster (2), A4 (3) | Evet |
| Telefon ekranı | Phone (9) | Evet |
| Dizüstü ekranı | PC (7). **"PC = dizüstü" doğrulanmalı:** README yalnızca "PC" diyor, masaüstü monitörü de kapsıyor olabilir | Evet |
| (kart dışı) | Pad (8) | Hayır, ayrı satır |
| (kart dışı) | Face Mask (4), Upper Body Mask (5), Region Mask (6), 3D Mask (10) | Hayır, ayrı satır |

### Işık

- README'deki ışık tablosu "Live, Normal, Strong, Back, Dark". Kodlar 0–4 sırasıyla varsayıldı; gerçek
  test kümesinde kodların dağılımı makaledeki oranlarla tutarlı. 0 = "Live" yani etiket yok: canlı görüntülerde ışık
  etiketi yok.
- H1'in "normal" ışığı `Normal` (1), "düşük" ışığı `Dark` (4).
- **Birincil test:** kartın üç saldırı grubundaki saldırılar birlikte, `Normal` ile `Dark` arasında hata (canlı kabul
  edilme) ve doğru sayıları, 2×2 `scipy.stats.chi2_contingency` (**Yates düzeltmesi açık**). Beklenen hücrelerden biri
  5'in altındaysa karar `scipy.stats.fisher_exact` ile verilir, ki-kare yine raporlanır. α = 0,05.
- **İkincil:** dört düzey (Normal, Strong, Back, Dark) × 2, ki-kare (2×2 dışında Fisher yok; beklenen < 5 ise sonuç
  "temkinli okunmalı" diye işaretlenir).
- Bilgi için: grup başına `Normal`–`Dark`. Canlılarda ışık etiketi varsa canlılar için de (BPCER) aynı test.
- Canlılarda ışık etiketi yoksa normal ışıktaki ACER'in BPCER'i **tüm canlı görüntülerden** hesaplanır ve rapor bunu
  yazar.

## Metrikler

Karar: `skor ≥ eşik` → canlı (sınır değer geçer, K-29 kural 6).

| Metrik | Tanım |
|---|---|
| APCER (saldırı türü / grubu başına) | Canlı kabul edilen saldırı sunumu / o türdeki saldırı sunumu |
| BPCER | Saldırı sayılan canlı sunum / canlı sunum |
| ACER | (max APCER + BPCER) / 2. Max, kartın üç grubu üzerinden. Gruplardan biri boşsa ACER tanımsız sayılır |
| %95 güven aralığı | Wilson, `statsmodels.stats.proportion.proportion_confint(method="wilson")`. Yalnızca oranlar için; ACER oran olmadığı için aralığı verilmez |

- ACER, OULU-NPU'dan gelen ve kartta istenen tanım. ISO/IEC 30107-3:2017'nin ACER gibi birleşik ölçütlerin
  kullanılmamasını önerdiği hatırlanıyor (**doğrulanmalı**). Rapor APCER ve BPCER'i her zaman ayrı da veriyor.
- K-29 gereği iki karar kuralı raporlanır: eşik (servis, birincil) ve `test.py`'nin argmax kararı. Fark 1/3 ≤ skor <
  0,5 ara bölgesinden gelir.

### H1 karar kuralı

| Kısım | Ölçüt |
|---|---|
| 1 | Normal ışıkta ACER < 0,10 |
| 2 | Birincil `Normal`–`Dark` testi anlamlı (p < 0,05) **ve** hata oranı düşük ışıkta daha yüksek. Test iki yönlü; düşük ışıkta hata azalmışsa hipotez desteklenmez. Hiç hata yoksa ya da hepsi hataysa artış yok sayılır |
| H1 | İki kısım da sağlanırsa **doğrulandı**, biri sağlanmazsa **doğrulanmadı**, veri yoksa **değerlendirilemedi** |

Karar ISO tarzı (birincil) ve sistem düzeyi (ikincil) için ayrı yazılır.

### Raporun tabloları (`report.py`)

| Bölüm | İçerik |
|---|---|
| H1 | İki değerlendirmede ACER (Normal), APCER Normal → Dark, test ve p, kısımlar, karar |
| 1 | Kartın üç grubu: APCER, BPCER, en büyük APCER, ACER; ISO ve sistem düzeyi yan yana, Wilson aralıkları |
| 2 | Ham türler (Pad ve maskeler dahil): N, yüz bulunan, FTA, oran (eşik), Wilson, oran (argmax) |
| 3 | Yakalanamayanlar: sınıf başına `OK` / `NO_FACE` / `MULTIPLE_FACES` / `INVALID_IMAGE` / `VALIDATION_ERROR` sayıları ve FTA |
| 4 | Işık başına grup APCER'leri, toplu APCER ve aralığı, ACER; testler tablosu (χ², sd, p, en küçük beklenen) |
| 5 | Skor dağılımı (p25, medyan, p75), ara bölgedeki görüntü sayısı, eşik ile argmax'ın ayrıştığı görüntüler |

## Çalıştırma

```powershell
cd vision
.venv\Scripts\python -m pip install -r requirements-deney.txt     # scipy, statsmodels (bir kez)
.venv\Scripts\python -m deney1.score_images --root C:\datasets\celeba-spoof --summary
.venv\Scripts\python -m deney1.score_images --root C:\datasets\celeba-spoof --out C:\datasets\d6\skorlar.csv
.venv\Scripts\python -m deney1.report C:\datasets\d6\skorlar.csv --out ..\docs\deney1\sonuc-celeba-spoof.md
```

- Model dosyaları `vision/models/` içinde olmalı (`vision/README.md`).
- `--limit N` yalnızca ilk N görüntüyü skorlar (deneme için).
- `--only-present`: etiket dosyasında olup diskte olmayan görüntüler atlanır (test kısmının yalnızca bir bölümü
  çıkarıldıysa). Kapsam ("test kümesinin alt kümesi: N/67.170 görüntü") `--summary` çıktısına ve CSV'nin ilk
  satırına (`# kapsam: N/T …`) yazılır; `report.py` bunu rapora "Kapsam" bölümü olarak ekler ve CSV'deki satır
  sayısıyla karşılaştırır. Alt küme parçalara göre oluştuğu için rastgele değil; rapor bunu belirtir. Bayrak yoksa
  eksik görüntüde durulur, CSV'de kapsam satırı olmaz.
- Benchmark'a göre (D1) görüntü başına ~15–25 ms; 67 bin görüntü tek iş parçacığıyla yaklaşık 20–30 dk.
- Skorlama ile rapor ayrı adımlar. CSV'nin üzerine yazılmaz; rapor her çalıştırmada yeniden üretilir ve elle
  düzenlenmez.
- **Skorlama yarıda kesilirse** (Ctrl+C, hata, kapanma) o ana kadarki satırlarla yarım bir CSV kalır ve betik
  devam etmez. Yeniden çalıştırmadan önce yarım dosya silinmeli ya da `--out` başka bir adla verilmeli; yarım CSV
  rapora verilmemeli (eksik görüntüler sessizce dışarıda kalır).

## Doğrulanacaklar (veri indirilince)

- [x] Drive'daki dosya listesi ve boyutları (indirme planı, 1. adım; kesin parça boyutu `celeba_zip plan` çıktısından)
- [x] Test alt kümesinin görüntü sayısı ve canlı/sahte dağılımı: 67.170 görüntü, 19.923 canlı, 47.247 sahte
  ([sonuçlar](sonuc-celeba-spoof.md))
- [x] Işık kodlarının sayısal karşılığı: 1–4 (Normal, Strong, Back, Dark) varsayımıyla dağılım makaledeki oranlarla
  tutarlı; canlılarda ışık etiketi yok (normal ışıktaki BPCER tüm canlılardan hesaplandı)
- [ ] Ortam kodlarının sayısal karşılığı
- [ ] "PC" türünün dizüstü ekranı olup olmadığı (makale ya da örnek görüntülerle)
- [ ] ISO/IEC 30107-3'ün ACER hakkındaki ifadesi

## Sınırlılıklar

- Silent-Face modelleri orijinalde başka bir yüz bulucunun kutusuyla eğitildi; servis MediaPipe kutusunu kullanıyor
  (alından daha dar, K-28). Ölçülen, sistemin gerçek davranışı; kutu farkının etkisi ayrıca ölçülmüyor.
- Wilson aralığı sunumların bağımsız olduğunu varsayar. CelebA-Spoof'ta aynı kişinin çok sayıda görüntüsü var,
  aralıklar belirsizliği olduğundan dar gösterebilir.
- CelebA-Spoof ünlü fotoğraflarından ve çeşitli cihazlarla çekilmiş saldırılardan oluşuyor; web kamerası koşulları için
  ekip kayıtları gerekli.

## Gelecek çalışma: ekip saldırı kayıtları (ekip üyelerinin kendi kayıtları, Deney 1 için ayrı rıza metniyle)

Proje süresinde yapılmadı; H1 yalnızca CelebA-Spoof ile değerlendirildi. Yapılacaksa gerekenler:
`vision/deney1/record_attack.py`, `vision/deney1/score_videos.py`, `docs/deney1/aydinlatma-ve-riza-v1.md` (Deney 1
rıza metni) ve kayıt protokolü. Tasarım:

- **Koşullar** (Öneri Formu): canlı, basılı fotoğraf, telefon ekranında fotoğraf, dizüstü ekranında video; her biri
  normal ve düşük ışıkta. Işık kayıt sırasında lüks ölçerle ölçülüp meta dosyasına yazılır (eşik değerleri protokolde,
  ekip kararı).
- **Kayıt aracı:** Deney 2 aracının (K-56) altyapısı yeniden kullanılır: PyAV ile kamera, MKV, rıza ekranı, repo dışına
  yazma, şifreli disk. Deney 2'nin rıza metni ve senaryoları Deney 1'i kapsamadığı için ("ayrı onay, ayrı seans")
  ayrı küçük bir araç olacak. Video başına sabit süre, 640×480, 30 fps (tarayıcıyla aynı).
- **Video düzeyinde karar:** birincil kural servisin doğrulama kuralının videoya uygulanması. Videodan sabit aralıkla
  kare örneklenir (ör. 2 fps). Kullanılabilir kare yarıdan azsa `NO_FACE`, herhangi bir karede 2+ yüz varsa
  `MULTIPLE_FACES`, aksi hâlde kullanılabilir karelerin ortalama skoru eşikle karşılaştırılır (K-29). İkincil:
  video, sistemdeki gibi ~150 ms aralıklı 3 karelik denemelere bölünür ve geçen denemelerin oranı raporlanır.
- **Deneme sayıları kayıttan önce sabitlenir.** Öneri: saldırı türü × ışık hücresi başına en az 30 video, ışık başına
  en az 30 canlı video (toplam ~240 video). %95 Wilson üst sınırı hiç hata yokken 20 videoda %16,1, 30'da %11,4,
  60'ta %6,0; 50 videoda 5 hata (%10) için aralık %4,3 – %21,4. Aynı kişinin videoları bağımsız olmadığı için kişi
  başına döküm de verilir.
- **Rıza:** ekip üyeleri de katılımcı sayılır; Deney 1 için ayrı aydınlatma metni ve açık rıza (`deney1-riza-v1`).
  Metin şunları kapsar: fotoğrafın basılması ve ekranda gösterilmesi, basılı kopyaların deney sonunda imhası, yüz
  şablonu çıkarılmaması, saklama süresi. Kayıtlar, Deney 1 rıza metni hazırlanıp ekip üyeleri onay verdikten sonra yapılır.
- Metrikler ve testler `metrics.py` ile aynı. Rapor kaynak veri setinden ayrı bir dosyada
  (`sonuc-ekip.md`) yer alır.
