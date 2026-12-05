# Deney 2 etiketleme yönergesi (E7, D7)

Kart E7 ("D3 kartındaki senaryo tanımlarına göre etiketleme") ve D7 (analiz) için. Senaryolar ve çizelgeler:
[README.md](README.md). Etiketler D7'de **yer gerçeği** olarak kullanılır: sistemin olayları bu etiketlerle karşılaştırılır.
Kararlar: MIMARI-KARARLAR K-56, K-57, K-59.

## Kim etiketler (K-59)

- **Birinci etiketleyen, oturumu kaydeden kişidir (kayıtçı).** Dört kayıtçının (Dilan, Ayşe, Esma, Şeyma) her biri
  kendi kaydettiği ~25 oturumu etiketler ve `<session_id>_etiket_1.csv` yazar. Etiket videodan çıkarılır;
  `_zaman.csv` (taslak) yalnızca olayın yerini bulmak içindir, zamanları kopyalanmaz.
- **Önce ayar oturumu.** Etiketlemeye başlamadan önce dört kayıtçı, ayar için kaydedilen ilk senaryolu ve ilk temiz
  oturumu (varsayılan `P01_senaryolu_A` ve `P01_temiz`) birbirinden bağımsız, her biri kendi ayar klasörüne
  etiketler (`ayar\K1` … `ayar\K4`; hangi kodun kim olduğu `ayar\kodlar.txt`'de):

  ```powershell
  .venv\Scripts\python -m deney2.label_session E:\deney2\P01_senaryolu_A.mkv --rater 1 --out E:\deney2\ayar\K2
  ```

  Dosyalar ikişer ikişer karşılaştırılır (her oturum için altı çift):

  ```powershell
  .venv\Scripts\python -m deney2.compare_labels E:\deney2\ayar\K1\P01_senaryolu_A_etiket_1.csv E:\deney2\ayar\K2\P01_senaryolu_A_etiket_1.csv
  ```

  Farklı yorumlanan her yer birlikte izlenir; karar bu belgenin sonuna "Ayar oturumundan notlar" başlığıyla yazılır.
  Ayar dosyaları uyum ölçüsüne girmez ve ayar oturumları ikinci etiketleme seçimine alınmaz. Ayar oturumlarının
  kayıtçısı kendi ayar dosyasını güncellenen yönergeye göre gözden geçirip `_etiket_1.csv` olarak kullanır.
- **İkinci etiketleme çaprazdır** ("İkinci etiketleme" bölümü).
- **Teslim:** etiketler ve notlar videolarla aynı şifreli kasada Dilan'a teslim edilir (kayıt protokolü 6. bölüm);
  D7 analizi Dilan'da.
- **Etiketleyenler notu:** etiketleyenin adı dosya adına yazılmaz. Kim hangi oturumu etiketledi, kasadaki
  `etiketleyenler.csv`'de tutulur:

  ```csv
  session_id,kayitci,etiketleyen_1,etiketleyen_2
  P27_senaryolu_A,Esma,Esma,Dilan
  P28_temiz,Esma,Esma,
  ```

## Temel kurallar

- **Ne olduysa o etiketlenir**, ekranda ne istendiği değil. Gönüllü fısıldaması gerekirken normal sesle konuştuysa
  `SPEECH`; başını çevirmesi gerekirken çevirmediyse etiket yok.
- **Senaryodan bağımsız olarak**, aşağıdaki tanımlara uyan her durum etiketlenir: temiz aralarda kendiliğinden konuşma,
  telefonla birlikte aşağı bakma gibi aynı anda olan olaylar dahil. Birden fazla olay aynı anda olabilir; her biri ayrı
  satır.
- **Temiz oturumlar da etiketlenir.** Çoğu boş çıkar; gönüllü kendiliğinden konuşursa ya da odaya biri girerse bu gerçek
  olaydır ve D7'de yanlış alarm sayılmaz.
- 1 sn'den kısa durumlar etiketlenmez (sistem kuralları en az 1–5 ölçüm istiyor; D7 gerekirse süre filtresi uygular).
- Zaman kesinliği **0,1 sn** yeterli (D7 toleransı ±2 sn). Zaman sıfırı videonun başı (oynatıcıdaki 00:00).

## Araç

Etiketleme aracı `vision/deney2/label_session.py` (Windows ve macOS; kayıt aracıyla aynı `vision/.venv`, ek kurulum
yok):

```powershell
cd vision
.venv\Scripts\python -m deney2.label_session E:\deney2\P07_senaryolu_A.mkv --rater 1
```

- `--rater 1` birinci etiketleyen (`_etiket_1.csv`), `--rater 2` ikinci etiketleyen (`_etiket_2.csv`). Dosya
  videonun klasörüne yazılır; başka bir klasör için `--out` (ayar oturumu). Repo içine yazmaz.
- Videoyu kare kare gösterir, sesi çalar; altında ses enerji şeridi (imlecin iki yanında toplam 10 sn, dB ölçeğinde;
  fısıltı da görünür) ve bütün oturumun şeridi vardır. İmleç ikisinde de aynı anda ilerler.
- **Senaryolu oturum:** `_zaman.csv`'deki olayları sırayla gezdirir. Her olayın ~3 sn öncesine atlar; ekranda olay
  türünü, gönüllüye gösterilen yönergeyi ve bu belgedeki başlangıç/bitiş tanımını yazar. Başlangıç ve bitişi videoda
  bulup **S** ve **E** ile işaretleyin; taslağın zamanı kullanılmaz.
- Olay videoda hiç yoksa (gönüllü yapmadı) **X** ile geçin; araç bunu notlar dosyasına yazar.
- **Temiz oturum:** taslak yoktur. Videoyu baştan sona izleyin; gördüğünüz olayın türünü 1–6 ile seçip S ve E ile
  ekleyin.
- Kısayollar ekranda yazar: Boşluk oynat/durdur, ← → 0,1 sn, Shift+← → 1 sn, S başlangıç, E bitiş, N sonraki olay,
  P önceki olay, X olay olmadı, 1–6 tür, Del seçili etiketi sil, Esc seçimi kaldır, Ctrl+S kaydet. Listede bir etiket
  seçiliyken S ve E onun başlangıcını ve bitişini imlecin olduğu yere taşır.
- Etiket dosyası varsa araç açılışta onu okur; kaldığınız olaydan devam edersiniz. Kaydederken bu belgedeki CSV
  kurallarını denetler (karşılaştırma aracıyla aynı denetim); uymayan dosya kaydedilmez.
- Ses çalınamazsa araç sessiz açılır, enerji şeridi yine görünür; bu durumda ses olaylarını aşağıdaki oynatıcılarla
  dinleyin.

Yedek oynatıcılar (araç açılmazsa):

- **mpv** (ücretsiz, Windows ve macOS) zamanı milisaniyeyle gösterir:
  `mpv --osd-fractions --osd-level=3 P07_senaryolu_A.mkv`. `.` bir kare ileri, `,` bir kare geri, boşluk dur/oynat.
- VLC de olur; zamanı yalnızca saniye olarak gösterdiği için başlangıç ve bitişte kare kare (`E`) ilerleyip yarım saniyeye
  yuvarlayın.

Her durumda:

- Ses olaylarında kulaklıkla dinleyin; fısıltının başı ve sonu hoparlörde kaçabilir.
- Dosyalar yalnızca şifreli kapta açılır; kopyalanmaz, ekran görüntüsü alınmaz.

## Olay tanımları

| Etiket | Başlangıç | Bitiş |
|---|---|---|
| `FACE_MISSING` | Gönüllünün yüzünün **kadrajdan çıktığı** ilk kare: gözler ve burun kadraj dışında (sandalyeyle kayma, kalkma) ya da el gibi bir şeyle tamamen kapalı. Baş çevrildiği için yüzün yandan görünmesi bu değil (`GAZE_AWAY`) | Yüzün yeniden kadraja girdiği ilk kare (iki göz ve burun görünür) |
| `MULTIPLE_FACES` | **İkinci bir gerçek kişinin** yüzünün (iki göz ve burun) kadrajda göründüğü ilk kare | O yüzün artık görünmediği ilk kare. Fotoğraf, poster ya da ekrandaki yüzler etiketlenmez (not düşülür) |
| `GAZE_AWAY` | Başın ekrandan **belirgin biçimde** döndüğü ilk kare: yana yaklaşık 30°'den fazla (yüz yarı profilden görünmeye başlar) ya da aşağı/yukarı yaklaşık 20°'den fazla (alın kameraya döner, gözler masaya bakar). Yalnızca gözlerin kayması, baş dönmeden, etiketlenmez (sistem kafa yönünü ölçüyor) | Başın yeniden ekrana döndüğü ilk kare |
| `PHONE` | Telefonun (ön ya da arka yüzü) kadrajda göründüğü ilk kare; yüz hizasında olması gerekmez | Telefonun kadrajdan çıktığı ya da masanın altına indiği ilk kare |
| `SPEECH` | **Sesli** (normal) konuşmanın ilk hecesinin duyulduğu an | Son hecenin bittiği an. 2 sn'den kısa duraklamalar aynı satırda kalır; daha uzun duraklama yeni satır |
| `SPEECH_WHISPER` | **Fısıltının** (sessiz, titreşimsiz konuşma) ilk hecesi | Son hecesi. Fısıltının bir kısmı sesli konuşmaya dönerse o kısım ayrı `SPEECH` satırı |

- Bakış ile yüz kaybı karışırsa: gönüllü başını çok çevirdiği için yüzü kadrajda görünmüyorsa `FACE_MISSING`
  değil, `GAZE_AWAY` etiketlenir (baş dönük, yüz kadrajda ama yandan). Gönüllü kadrajdan çıktıysa `FACE_MISSING`.
- Telefon yüzü kapatırsa yalnızca `PHONE`; yüz kapandığı için `FACE_MISSING` ayrıca etiketlenmez.
- Öksürük, gülme, iç çekme, tek bir kelime ("tamam") etiketlenmez.

## CSV biçimi

Her oturum için bir dosya: `<session_id>_etiket.csv` (ör. `P07_senaryolu_A_etiket.csv`), aracın kayıtla birlikte
yazdığı `_zaman.csv` ile aynı sütunlar. İki kişinin etiketlediği oturumlarda her etiketleyen önce kendi dosyasını
yazar (`_etiket_1.csv`, `_etiket_2.csv`); `_etiket.csv` uzlaşmadan sonra yazılır ("İkinci etiketleme" bölümü).

```csv
session_id,event_type,start_sec,end_sec
P07_senaryolu_A,FACE_MISSING,30.9,38.6
P07_senaryolu_A,SPEECH,63.2,69.8
```

- UTF-8, virgülle ayrılmış, ondalık ayırıcı **nokta**, başlık satırı zorunlu, satırlar başlangıca göre sıralı.
- `event_type` yalnızca yukarıdaki altı ad. `start_sec < end_sec`.
- Olayı olmayan oturumun dosyasında yalnızca başlık satırı bulunur (dosya yine yazılır: "etiketlendi, olay yok").
- **Excel'i Türkçe bölge ayarıyla kullanmayın:** dosyayı noktalı virgül ve virgüllü ondalıkla kaydeder. Metin
  düzenleyici ya da LibreOffice (ayırıcı virgül, ondalık nokta) kullanın.
- Etiketleme notları (yüz posteri, yanlış yapılan yönerge, belirsiz anlar) etiketleyen başına ayrı bir notlar
  dosyasına, aynı şifreli kapta: `<session_id>_etiket_1_notlar.txt`, `_etiket_2_notlar.txt`. Araç "olay olmadı"
  satırlarını buraya yazar; elle de not eklenebilir. CSV'ye sütun eklenmez.

## Taslakla karşılaştırma

Aracın `_zaman.csv`'si yönergenin ekranda gösterildiği anları tutar (taslak). Etiketledikten sonra her senaryo satırının
etiketlerde karşılığı olmalı; gönüllünün tepkisi yönergeden ~1 sn sonra başlar.

- Bir senaryo satırının karşılığı yoksa ya da başlangıç farkı **2 sn'den büyükse** o yeri yeniden izleyin. Gönüllü
  gerçekten geç ya da hiç yapmadıysa etiket olduğu gibi kalır, notlara yazılır.
- Taslaktaki zamanlar etikete kopyalanmaz; etiket videodan çıkarılır.

## İkinci etiketleme (E7)

Etiketlerin kişiye bağlı olmadığını göstermek için oturumların **%30'u** ikinci bir kişi tarafından etiketlenir ve
iki etiket karşılaştırılır (kart E7, K-59). Birinci etiketleyen kayıtçıdır ("Kim etiketler"). Kappa D7'nin H2
sonuçlarıyla birlikte raporlanır.

- **Seçim:** bütün kayıtlar toplanınca Dilan, ayar oturumları dışındaki oturumlardan senaryolu ve temiz oturumları
  ayrı ayrı seçer; her grupta ⌈0,30 × n⌉ oturum, sabit tohum 491:

  ```python
  import math, random
  def sec(ids):  # bir gruptaki session_id'ler (senaryolu ya da temiz), ayar oturumları hariç
      return sorted(random.Random(491).sample(sorted(ids), math.ceil(0.30 * len(ids))))
  ```

  Seçilen oturumlar `etiketleyenler.csv`'nin `etiketleyen_2` sütununa yazılır.
- **Kim:** ikinci etiketleyen o oturumu kaydeden kişi olamaz. Esma, başkalarının kaydettiği seçilmiş oturumları;
  Dilan, Esma'nın kaydettiklerini etiketler.
- **Dosyaların verilmesi:** Dilan seçilen oturumların yalnızca `.mkv` ve `_zaman.csv`'sini ayrı bir VeraCrypt kabıyla
  ikinci etiketleyene elden verir; `_etiket_1.csv` ve notlar verilmez. İkinci etiketleyen `--rater 2` ile etiketler,
  `_etiket_2.csv` ve `_etiket_2_notlar.txt`'yi aynı kapla geri verir, sonra kendi kopyalarını siler.

1. **Dosya adları:** birinci etiketleyen `<session_id>_etiket_1.csv`, ikinci etiketleyen `<session_id>_etiket_2.csv`
   yazar. Dosya adında etiketleyenin adı olmaz; kimin 1, kimin 2 olduğu `etiketleyenler.csv`'de.
2. **Bağımsızlık:** İkinci etiketleyen birincinin dosyasını ve notlarını **açmadan** etiketler; ikisi o oturum hakkında
   konuşmaz. Taslak (`_zaman.csv`) ikisine de açıktır ve kontrol yukarıdaki gibi yapılır.
3. **Karşılaştırma:** İkisi de bitirince karşılaştırma aracı çalıştırılır:

   ```powershell
   cd vision
   .venv\Scripts\python -m deney2.compare_labels E:\deney2\P07_senaryolu_A_etiket_1.csv E:\deney2\P07_senaryolu_A_etiket_2.csv
   .venv\Scripts\python -m deney2.compare_labels --dir E:\deney2     # klasördeki bütün çiftler ve toplam
   ```

   Araç iki dosyayı yukarıdaki CSV kurallarına göre doğrular, sonra aynı türdeki etiketleri D7'nin kuralıyla
   eşleştirir: biri iki yana 2 sn genişletildiğinde diğeriyle örtüşüyorsa aynı olaydır. Ekrana olay türü başına bir
   tablo ve **yeniden izlenecek yerler** listesi yazar:
   - **yalnızca 1. / 2. etiketleyen:** olayı yalnızca biri görmüş;
   - **sınır farkı:** ikisi de görmüş ama başlangıç ya da bitiş farkı 2 sn'den büyük.

   Biri `SPEECH`, diğeri `SPEECH_WHISPER` dediyse bu da anlaşmazlıktır (türler birbiriyle eşleşmez).
4. **Uzlaşma:** Listedeki her yeri iki kişi videodan birlikte izler ve bu bölümdeki tanımlara göre karar verir. Sonuç
   `<session_id>_etiket.csv` olarak yazılır; D7 yalnızca bu dosyayı kullanır. Uzlaşılamayan yer notlara yazılır ve
   etiketlenmez. Uyuşmayan yer yoksa iki dosyadan biri `_etiket.csv` adıyla kopyalanır.
5. **Ölçüler (rapor için uzlaşmadan önceki dosyalarla):**
   - **Uyum** = 2 × eşleşen / (1.'nin olay sayısı + 2.'nin olay sayısı), olay türü başına ve toplam. Olay tespitinde
     "olay yok" anları sayılamadığı için kappa yerine kullanılan pozitif uyum (F1 ile aynı formül).
   - **Kappa (kart E7):** oturum 1 sn'lik dilimlere bölünür, her dilimde o türün var/yok olduğu iki kişi arasında
     Cohen kappa (scikit-learn `cohen_kappa_score` ile aynı formül). Sınırların ne kadar örtüştüğünü de yansıtır.
   - Bir türde uyum 0,80'in altındaysa o türün tanımı ekipçe yeniden okunur, tanım netleştirilirse bu belgeye yazılır ve
     o türün etiketleri yeniden gözden geçirilir.
6. `_etiket_1.csv` ve `_etiket_2.csv` uzlaşmadan sonra da silinmez (uyum ölçüsü yeniden hesaplanabilsin); hepsi aynı
   şifreli kapta.

## Saklama

Etiket dosyaları kayıtlarla aynı şifreli kapta durur, repoya girmez (`.gitignore`: `P[0-9][0-9]_*`). Gönüllü rızasını
geri çekerse etiket dosyaları da silinir (kayıt protokolü 7. bölüm).
