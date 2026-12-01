# Deney 2 etiketleme yönergesi (E7, D7)

Kart E7 ("D3 kartındaki senaryo tanımlarına göre etiketleme") ve D7 (analiz) için. Senaryolar ve çizelgeler:
[README.md](README.md). Etiketler D7'de **yer gerçeği** olarak kullanılır: sistemin olayları bu etiketlerle karşılaştırılır.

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

- **mpv** (ücretsiz, Windows ve macOS) zamanı milisaniyeyle gösterir:
  `mpv --osd-fractions --osd-level=3 P07_senaryolu_A.mkv`. `.` bir kare ileri, `,` bir kare geri, boşluk dur/oynat.
- VLC de olur; zamanı yalnızca saniye olarak gösterdiği için başlangıç ve bitişte kare kare (`E`) ilerleyip yarım saniyeye
  yuvarlayın.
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
yazdığı `_zaman.csv` ile aynı sütunlar:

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
- Etiketleme notları (yüz posteri, yanlış yapılan yönerge, belirsiz anlar) ayrı bir notlar dosyasına, aynı şifreli
  kapta; CSV'ye sütun eklenmez.

## Taslakla karşılaştırma

Aracın `_zaman.csv`'si yönergenin ekranda gösterildiği anları tutar (taslak). Etiketledikten sonra her senaryo satırının
etiketlerde karşılığı olmalı; gönüllünün tepkisi yönergeden ~1 sn sonra başlar.

- Bir senaryo satırının karşılığı yoksa ya da başlangıç farkı **2 sn'den büyükse** o yeri yeniden izleyin. Gönüllü
  gerçekten geç ya da hiç yapmadıysa etiket olduğu gibi kalır, notlara yazılır.
- Taslaktaki zamanlar etikete kopyalanmaz; etiket videodan çıkarılır.

## Saklama

Etiket dosyaları kayıtlarla aynı şifreli kapta durur, repoya girmez (`.gitignore`: `P[0-9][0-9]_*`). Gönüllü rızasını
geri çekerse etiket dosyaları da silinir (kayıt protokolü 7. bölüm).
