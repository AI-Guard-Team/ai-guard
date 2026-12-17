# Deney 2 kayıt protokolü (operatör için)

Kart D3. Bu belge kaydı yapan ekip üyesi (operatör, kayıtçı) içindir. Tasarım ve çizelgeler: [README.md](README.md).
Aracın ayrıntıları: `vision/deney2/record_session.py` (`--help`). Kararlar: MIMARI-KARARLAR K-56, K-59.

Kaydettiğin oturumları etiketleyen de sensin (K-59): [etiketleme yönergesi](etiketleme-yonergesi.md), 6. bölüm.

**Danışman kararları (1 Aralık 2026 toplantısı):** en az 50 gönüllü; her gönüllüyle 7 dk senaryolu + 5 dk temiz
oturum. Gönüllü kayıtları **yalnızca Deney 2 içindir**; başka bir deneyde ya da amaçla kullanılmaz. Deney 3'te (A6)
gönüllü videoları değil, ekip üyelerinin kendi videoları kullanılır.

Gönüllü başına süre ~30 dk: anlatım ve rıza ~8 dk, senaryolu oturum 7 dk, ara 2–3 dk, temiz oturum 5 dk, kontrol ve
dosyalar ~5 dk.

## 0. Bir kez yapılacaklar

1. **Python ortamı.** `vision/README.md`'deki gibi `vision/.venv` (Python 3.11) ve `pip install -r requirements.txt`.
   Ek paket gerekmez (PyAV, numpy, tkinter).
   - **macOS:** Python python.org'dan ya da uv ile kurulmalı (Homebrew Python'da `brew install python-tk@3.11` gerekir).
     Sistem Ayarları → Gizlilik ve Güvenlik → **Kamera** ve **Mikrofon**: kullandığın uçbirime (Terminal, iTerm ya da
     VS Code) izin ver. Araç Mac'te ekipte henüz denenmedi; Mac'li operatör ilk gerçek kayıttan önce 4. adımdaki deneme
     kaydını yapıp sonucu ekibe yazmalı.
2. **Şifreli disk: VeraCrypt.** Windows 11 Home'da BitLocker yok; ekipte ortak çözüm VeraCrypt (ücretsiz, Windows ve
   macOS). Kendi bilgisayarında ya da harici diskte bir **kayıt kabı** oluştur (ör. `deney2-kayit.hc`, en az 10 GB; gönüllü
   başına ~450 MB: deneme kaydında 30 sn = 18 MB). Güçlü bir parola seç; parola yalnızca ekipte, yazılı mesajla
   paylaşılmaz.
   - Kap dosyası ve bağlandığı sürücü **OneDrive, iCloud, Google Drive ya da Dropbox ile eşitlenen bir klasörde olamaz.**
     Windows 11'de Masaüstü ve Belgeler çoğu zaman OneDrive'a eşitlenir; kabı `C:\deney2\` gibi eşitlenmeyen bir yere koy.
   - Bulut yükleme yok, e-posta ya da mesajla dosya gönderme yok.
3. **Kimlik eşleştirme listesi** ayrı bir VeraCrypt kabında (ör. `deney2-kimlik.hc`), kayıt kabından **ayrı parola**
   ile. Sütunlar: P kodu, ad soyad, iletişim, kayıt tarihi, senaryo (A/B), rıza sürümü, oturumlar tamam mı, geri çekme.
   Bu liste kayıtlarla aynı yerde durmaz, kimseyle paylaşılmaz; proje sonunda sorumluya (veri sorumlusu adına
   Dilan Özmen, Deney 2 sorumlusu) teslim edilir.
4. **Kimlik aralığın.** Kayıtları dört kayıtçı yapar; kimlikler çakışmasın diye her kayıtçının aralığı ayrı:

   | Kayıtçı | Aralık |
   |---|---|
   | Dilan | P01–P13 |
   | Ayşe | P14–P26 |
   | Esma | P27–P38 |
   | Şeyma | P39–P50 |
   | Yedek (bir kayıtçının aralığı biterse; kullanılan kod gruba yazılır) | P51–P89 |
   | Deney 3 ekip videoları (gönüllü değil, A6) | P90–P99 |

   Yağmur kayıt yapmaz; gönüllü bulmaya ve `MULTIPLE_FACES` yönergesinde ikinci kişi olarak yardım eder.

   Kimlikleri sırayla kullan; bir kimlik yarıda kalsa ya da gönüllü vazgeçse de **yeniden kullanılmaz**. Senaryo
   kimlikten gelir: **tek → A, çift → B** (araç başkasını kabul etmez); sırayla kullanınca A ve B kendiliğinden
   dönüşümlü olur.
5. **Ekip üyelerinin rızası.** `MULTIPLE_FACES` için ikinci kişi **operatör** ya da yardım eden ekip üyesidir (Yağmur);
   onun yüzü de kayda girer. Her ekip
   üyesi [aydınlatma metnini](aydinlatma-ve-riza-v1.md) okur ve rızasını **bir kez yazılı** (e-postayla sorumluya) verir.
   Ekip üyesi olmayan biri ikinci kişi olamaz.

## 1. Her kayıt gününden önce: deneme kaydı

1. VeraCrypt kayıt kabını bağla (ör. `E:`), içinde bir klasör aç (ör. `E:\deney2`).
2. Kamerayı kullanan bütün uygulamaları kapat (Teams, Zoom, tarayıcı sekmeleri, Kamera uygulaması).
3. Aygıtları listele, doğru kamera ve mikrofonu not et:
   ```powershell
   cd vision
   .venv\Scripts\python -m deney2.record_session --list-devices
   ```
4. Deneme kaydı (30 sn, rıza istemez, kimlik P00). Kırmızı "ŞİMDİ" yazısında (5. ve 25. sn) kameranın önünde
   **tek bir kez** el çırp; art arda alkış senkron ölçümünde kullanılamaz.
   ```powershell
   .venv\Scripts\python -m deney2.record_session --session deneme --out E:\deney2 --camera "USB webcam" --mic "Mikrofon (Realtek(R) Audio)"
   .venv\Scripts\python -m deney2.check_recording E:\deney2\P00_deneme.mkv
   ```
5. Sonuç "bütün kontroller geçti" olmalı (640×480, 28–31 fps, düşen kare ≤ %1, ses var, ses–görüntü başlangıç ve bitiş
   farkı ≤ 0,2 sn, ses boşluğu ≤ 0,1 sn, alkış farkı ≤ 0,2 sn). Geçmezse 8. bölüm.
6. Deneme dosyalarını sil (`P00_deneme.mkv`, `P00_deneme_meta.json`).

## 2. Ortam

- **Oda:** sessiz, kapı kapalı; televizyon, müzik, konuşan biri yok. Kayıt boyunca odada gönüllü, operatör ve varsa
  yardım eden ekip üyesinden başka kimse olmaz (başkasının yüzü ve sesi kayda girmesin; temiz oturumda yanlış alarm
  olur).
- **Arka plan:** sade. Duvarda insan yüzlü poster, fotoğraf ya da ekran olmasın (sistem onları yüz sayabilir).
- **Işık:** önden ya da yandan; pencere ya da lamba gönüllünün **arkasında olmasın**. Işık azsa web kamerası kare hızını
  düşürür (check_recording "Kare hızı" uyarısı).
- **Kamera:** bilgisayar masada, kamera göz hizasına yakın, **gönüllü kadrajın ortasında** (kamera yandan bakarsa
  dinlenmede bile kafa yönü birkaç derece kayık ölçülür, K-28). Mesafe ~50–70 cm; yüz kadraj genişliğinin ~1/4–1/3'ü.
  Kadrajı kayıttan önce Windows'ta **Kamera** uygulamasıyla, macOS'ta **Photo Booth** ile kontrol et, sonra o uygulamayı
  kapat.
- **Mikrofon:** bilgisayarın kendi mikrofonu. Kulaklık, Bluetooth kulaklık ya da harici mikrofon yok (sınava giren
  adayın tipik düzeni). Giriş düzeyini kayıtlar boyunca değiştirme.
- **Telefon:** PHONE olayı için **operatörün telefonu** kullanılır, ekranı boş bir ana ekranda ya da kapalı; bildirimler
  sessizde (gönüllünün telefonundaki kişisel bilgiler kayda girmesin). Telefon olay dışında kadrajın dışında durur.
- **Operatörün yeri:** kadrajın dışında, ekranı görebileceği bir yerde; kayıt boyunca **konuşmaz** (temiz arada ve temiz
  oturumda konuşma SPEECH olur).

## 3. Gönüllüye anlatım (kayıttan önce, sözlü)

**18 yaşından küçük gönüllü alınmaz.** Rıza ekranında "18 yaşını doldurdum" kutusu işaretlenmeden onay verilemez;
operatör yaşından emin değilse kaydı yapmaz.

1. Çalışmanın amacını kısaca anlat: çevrim içi sınav gözetim sisteminin kamera ve ses olaylarını ne kadar doğru
   bulduğunu ölçmek; kişi değerlendirilmiyor.
2. İki kayıt olacağını söyle: 7 dk yönergeli, 5 dk yönergesiz. Video ve ses kaydedilir.
3. Ekrandaki yönergeleri göster: sarı "Hazırlan" (3 sn), kırmızı "ŞİMDİ" (yönerge süresince uygula), "Bitti" (ekrana
   dön, sessiz kal). Bakışta başını **yaklaşık 45°** çevirmesini, 90° değil; telefonu **yüz hizasına** kaldırıp ekranına
   bakmasını, kulağına götürmemesini; cümleleri normal sesle ya da gerçekten fısıldayarak okumasını iste.
4. İstediği an durdurabileceğini, katılmamanın ya da yarıda bırakmanın hiçbir sonucu olmadığını söyle.
5. Aydınlatma metnini **ekranda kendisinin okuyacağını** ve onayı kendisinin vereceğini söyle; sorularını yanıtla.

## 4. Senaryolu oturum (7 dk)

1. Kimlik listesine gönüllüyü yaz, sıradaki P kodunu ver (ör. P07 → senaryo A).
2. Aracı başlat:
   ```powershell
   .venv\Scripts\python -m deney2.record_session --participant P07 --scenario A --session senaryolu --out E:\deney2 --camera "USB webcam" --mic "Mikrofon (Realtek(R) Audio)"
   ```
   Araç kimliği (P01–P99, ad kabul etmez), senaryoyu (tek A, çift B), klasörü (var olmalı, repo dışında olmalı) ve
   aynı adlı dosya olup olmadığını kamera açılmadan önce kontrol eder.
3. **Rıza:** ekranda aydınlatma metni açılır. Gönüllü okur, üç kutuyu işaretler (okudum, açık rıza, 18 yaşını
   doldurdum), **"Onaylıyorum"**'a kendisi tıklar.
   Operatör gönüllü adına tıklamaz. "Onaylamıyorum" seçilirse kamera hiç açılmaz, hiçbir dosya yazılmaz; gönüllüye
   teşekkür et, kimlik listesine "rıza yok" yaz (kod yeniden kullanılmaz).
4. Gönüllüye **katılımcı kodunu** ver (küçük bir kâğıda yaz ya da kendisi not etsin): geri çekme talebinde bu kodla
   yazabilir. Kodu mesajla gönderme.
5. Bilgi ekranında **"Başla"**'ya tıklanınca kamera açılır ve süre başlar. İlk olay 30. saniyede.
6. `MULTIPLE_FACES` yönergesinde ("İkinci kişi kadraja girsin") operatör ya da yardım eden ekip üyesi gönüllünün yanına
   ya da arkasına geçer, yüzü kameraya görünür, "Bitti" yazısında kadrajdan çıkar.
7. Kayıt 420. saniyede kendiliğinden biter. Durdurmak gerekirse (gönüllü isterse) **Esc'ye iki kez** bas; meta dosyasında
   `completed: false` olur. Gönüllü yarıda bırakıp verilerinin silinmesini isterse 7. bölüm.

## 5. Temiz oturum (5 dk)

1. 2–3 dk ara ver. Telefon kadrajdan uzakta.
2. ```powershell
   .venv\Scripts\python -m deney2.record_session --participant P07 --session temiz --out E:\deney2 --camera "USB webcam" --mic "Mikrofon (Realtek(R) Audio)"
   ```
3. Rıza ekranı yeniden gelir (her oturum için ayrı rıza kaydı tutulur).
4. Gönüllüye: "Ekrandaki soruları sınav çözer gibi sessizce, zihninden cevapla; konuşma, kâğıt ve telefon kullanma; doğal
   davran." Operatör kadraj dışında ve sessiz.

## 6. Kayıttan sonra

1. Her iki dosyayı kontrol et:
   ```powershell
   .venv\Scripts\python -m deney2.check_recording E:\deney2\P07_senaryolu_A.mkv
   .venv\Scripts\python -m deney2.check_recording E:\deney2\P07_temiz.mkv
   ```
   Gerçek oturumlarda alkış olmadığı için "Alkış senkronu" yalnızca bilgi satırıdır; diğerleri "TAMAM" olmalı.
2. Dosyalar zaten şifreli kaptaki klasöre yazıldı. Başka bir yere (masaüstü, USB bellek, bulut) **kopyalama**.
3. Kimlik listesine oturumların tamam olduğunu yaz.
4. **Etiketleme (K-59):** kaydettiğin oturumları [etiketleme yönergesine](etiketleme-yonergesi.md) göre `--rater 1` ile
   etiketle; ilk oturumlardan önce ayar oturumu yapılır. Etiket ve notlar kayıtlarla aynı klasörde
   (`_etiket_1.csv`, `_etiket_1_notlar.txt`).
5. Gün sonunda VeraCrypt kaplarını ayır (dismount).
6. **Toplama:** proje sorumlusunun belirlediği günde dosyalar (kayıtlar, `_etiket_1.csv` ve notlar dahil), VeraCrypt
   ile şifrelenmiş harici bir diskle elden Dilan'a (Deney 2 ve D7 sorumlusu) teslim edilir; teslimden sonra
   operatörün kabındaki kopyalar silinir. Ağ ya da bulut üzerinden aktarım yok.
7. Bir oturum tekrarlanacaksa (kontrol geçmedi, araç durdu): araç dosyaların üzerine yazmaz. Hatalı dosyaları aynı
   kaptaki `hatali\` klasörüne taşı, oturumu aynı kodla yeniden kaydet, hatalı dosyaları sonra sil.

## 7. Geri çekme talebi

Gönüllü rızasını istediği zaman geri çekebilir ([aydınlatma metni](aydinlatma-ve-riza-v1.md)). Talep
202303011031@dogus.edu.tr adresine gelir.

1. Sorumlu kişi talebi aldığı gün P kodunu kimlik listesinden bulur ve kaydı yapan operatöre haber verir.
2. O koda ait **bütün dosyalar** her yerden silinir: `.mkv`, `_zaman.csv`, `_meta.json`, `_etiket*.csv`,
   `_etiket_*_notlar.txt`, D7 analizinin `_olcum.jsonl` ve `_sistem.csv`'si; toplama diskindeki ve ikinci etiketleme
   kabındaki kopyalar dahil. `etiketleyenler.csv`'de ve analizin oturum raporlarında (`deney2_analiz.md`,
   `deney2_analiz_oturumlar.csv`) o kodun satırları da silinir; analiz yeniden çalıştırılırsa bu iki dosya baştan
   yazılır.
3. Kimlik listesinde ad ve iletişim silinir; satırda yalnızca "P07 – geri çekildi – <tarih> – silindi" kalır (kod
   yeniden kullanılmasın ve silmenin yapıldığı izlenebilsin).
4. Gönüllüye silindiği bildirilir (en geç 30 gün içinde, KVKK m. 13).
5. Toplu sonuçlar (yüzdeler, tablolar) kişiyi tanıtmadığı için yayımlanmışsa geri alınamaz; metinde böyle yazıyor.

## 8. Sorun giderme

| Belirti | Ne yap |
|---|---|
| "Kamera … açılamadı" / aygıt hatası | Kamerayı kullanan uygulamayı kapat; `--list-devices` ile adı kontrol et; Windows Ayarlar → Gizlilik → Kamera ve Mikrofon'da masaüstü uygulamalarına izin ver; macOS'ta uçbirime izin ver |
| "Could not set video options" | Kamera 640×480 30 fps vermiyor; başka bir kamera dene (harici USB kamera), ekibe yaz |
| "Çıktı klasörü repo içinde" | Klasör `ai-guard` reposunun içinde; VeraCrypt kabındaki klasörü ver |
| "Çıktı klasörü yok" | Kap bağlı değil ya da klasör açılmamış |
| "Bu oturumun dosyaları zaten var" | 6.7'deki gibi eskileri `hatali\`'ye taşı |
| "senaryo A olmalı" | Kimlik tek ise A, çift ise B; kimliği yanlış yazmış olabilirsin |
| Kare hızı < 28 fps | Işığı artır (önden); kamera otomatik pozlamada kare hızını düşürüyor |
| Düşen kare > %1 | Bilgisayarı prize tak, ağır uygulamaları kapat, yeniden dene |
| Ses yok / çok kısık (< −60 dBFS) | Doğru mikrofonu seç (`--mic`); Windows Ses ayarlarında giriş düzeyini kontrol et |
| Başlangıç/bitiş farkı > 0,2 sn ya da ses boşluğu > 0,1 sn | Bluetooth ses aygıtlarını kapat, yerleşik mikrofonu seç, deneme kaydını tekrarla; sürerse ekibe yaz |
| Deneme kaydında "tek alkış bulunamadı" | Art arda değil, tek ve güçlü bir alkış; elleri kameranın önünde |
| Alkış farkı > 0,2 sn | Deneme kaydını bir kez daha yap; tekrar ederse ekibe yaz, gerçek kayıt yapma |
| macOS: `No module named '_tkinter'` | Homebrew Python: `brew install python-tk@3.11`, ya da python.org Python kullan |
| Gönüllü yönergeyi kaçırdı ya da yanlış yaptı | Kaydı durdurma; etiketleme yönergesine göre olan neyse o etiketlenir. Kimlik listesine not düş |
