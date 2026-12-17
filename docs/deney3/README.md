# Deney 3: olay işleme gecikmesi (H3) — sonuçlar

Kart: **A6**. Kod: `tests/load/` (`locustfile.py`, `kosu.py`, `analiz.py`); nasıl çalıştırıldığı
`tests/load/README.md` ve `tests/load/OLCUM-GUNU.md`. Kararlar: **[K-55](../MIMARI-KARARLAR.md)**. H3'ün eşiğiyle
karşılaştırma raporda (A7); burada yalnızca ölçüm.

Bu klasördekiler `analiz.py`'nin çıktısı (`--saat-farki-kosu`): `kosular.csv` (60 koşu), `kosullar.csv` (6 koşul),
`kruskal_wallis.csv`, grafikler, koşu planı (`plan.csv`) ve ölçülen saat farkları (`saat_farki.csv`). Olay başına
gecikmeler (`gecikmeler.csv`, 10 680 satır) repoya alınmadı; aynı komutla yeniden üretiliyor.

## Ortam ve tasarım

| | |
|---|---|
| Tarih | 17 Aralık 2026, 01:49 – 09:30 (60 koşu, tek gece) |
| Sunucu | Yağmur'un bilgisayarı: i7-13700H, 16 GB, Windows 11; Docker Desktop 28.3 (WSL2), `.wslconfig` ile **8 çekirdek, 12 GB** (kartın test donanımı) |
| Sunucu yapılandırması | Docker Compose (api, vision, postgres, web); `VISION_WORKERS=4`, `VISION_ORT_THREADS=1`; saklama görevi kapalı |
| Yük | Ayşenur'un bilgisayarı (sunucudan ayrı): i7-6700HQ (4 çekirdek, 8 iş parçacığı), 16 GB, Windows 10; Python 3.11, Locust 2.47 (tek süreç) |
| Ağ | Ev modemi, Wi-Fi; iki bilgisayar aynı yerel ağda |
| Koşullar | 10 / 25 / 50 sanal aday × 1 / 2 kare/sn × 10 tekrar = 60 koşu, sabit tohumla karışık sırada; ölçüm 5 dk |
| Videolar | Ekibin çektiği 7 video (P92, P93, P95–P99); adaylar videoları sırayla paylaşıyor (aşağıda "Sapmalar") |

Bütün koşularda bütün adaylar doğrulamayı geçip ölçüme girdi (`hazir` = aday, `basarisiz` = 0); yarıda kalan ya da
yeniden yapılan koşu yok.

## Sonuçlar

Tekrarların ortalaması (parantez içinde tekrarlar arası standart sapma). Gecikme: olayı tamamlayan karenin (ya da
ses parçasının) gönderimi → `events.received_at`.

| Aday | Kare/sn | Olay | Ort. gecikme (ms) | p95 gecikme (ms) | Kare yanıtı p95 (ms) | İşlenemeyen kare | Vision CPU (%) | API CPU (%) |
|---|---|---|---|---|---|---|---|---|
| 10 | 1 | 603 | 63 (7) | 147 (11) | 155 | %0,00 | 58 | 12 |
| 10 | 2 | 647 | 66 (7) | 157 (24) | 152 | %0,09 | 75 | 18 |
| 25 | 1 | 1 538 | 90 (12) | 215 (43) | 217 | %0,00 | 138 | 26 |
| 25 | 2 | 1 661 | 108 (14) | 268 (67) | 263 | %0,72 | 190 | 38 |
| 50 | 1 | 2 985 | 272 (27) | 728 (94) | 759 | %1,9 | 317 | 51 |
| 50 | 2 | 3 246 | 479 (58) | 1 090 (222) | 1 053 | **%32,7** | 371 | 61 |

İşlemci yüzdesi Docker'ın ölçtüğü gibi: 100 = 1 çekirdek, sınır 800. Vision belleği bütün koşullarda ~1,2 GB (4
işçi), API ≤ 570 MB, PostgreSQL ≤ 210 MB.

![Ortalama gecikme](gecikme_ort_ms.png)
![p95 gecikme](gecikme_p95_ms.png)
![İşlenemeyen kare oranı](islenemeyen_oran.png)
![Vision işlemci](vision_cpu_ort.png)
![API işlemci](api_cpu_ort.png)

### Kruskal–Wallis (gözlem birimi koşu, her grupta n = 10)

| Karşılaştırma | Ort. gecikme H | p | p95 gecikme H | p |
|---|---|---|---|---|
| 1 kare/sn: 10 / 25 / 50 aday | 25,3 | 3,2·10⁻⁶ | 25,8 | 2,5·10⁻⁶ |
| 2 kare/sn: 10 / 25 / 50 aday | 25,8 | 2,5·10⁻⁶ | 25,3 | 3,2·10⁻⁶ |
| 10 aday: 1 / 2 kare/sn | 0,57 | 0,45 | 0,28 | 0,60 |
| 25 aday: 1 / 2 kare/sn | 7,8 | 0,005 | 4,5 | 0,034 |
| 50 aday: 1 / 2 kare/sn | 14,3 | 0,0002 | 14,3 | 0,0002 |
| Altı koşul | 54,8 | 1,4·10⁻¹⁰ | 53,5 | 2,6·10⁻¹⁰ |

- Aday sayısı iki kare hızında da gecikmeyi anlamlı artırıyor.
- Kare hızının etkisi 10 adayda yok, 25 ve 50 adayda var.
- Çoklu karşılaştırma düzeltmesi yapılmadı. Bonferroni ile (12 test, eşik 0,0042) yalnızca "25 aday: kare hızı"
  anlamlılığını yitiriyor.

### Gönderilemeyen kareler

Sanal aday da tarayıcı gibi bir önceki kare yanıtlanmadan yenisini göndermiyor; o tik atlanıyor (K-45). Sunucu
yavaşladıkça planlanan kare hızına ulaşılamıyor:

| Koşul | Planlanan kare (tik) | Gönderilen | Atlanan | Reddedilen | Vision'ın analiz edemediği |
|---|---|---|---|---|---|
| 10 / 1 | 30 000 | 29 999 (%100) | 1 | 0 | 0 |
| 10 / 2 | 60 000 | 59 952 (%99,9) | 48 | 6 | 1 |
| 25 / 1 | 75 000 | 74 997 (%100) | 3 | 0 | 0 |
| 25 / 2 | 150 000 | 148 938 (%99,3) | 1 062 | 19 | 0 |
| 50 / 1 | 150 000 | 147 127 (%98,1) | 2 873 | 0 | 1 |
| 50 / 2 | 300 000 | 202 111 (**%67,4**) | 97 889 | 11 | 89 |

İşlenemeyen kare oranı atlanan kareleri de içeriyor (K-55): 50 aday / 2 kare/sn'deki %32,7'nin neredeyse tamamı
gönderilemeyen kare. Sunucuya ulaşan kareler hemen hepsi işlendi (reddedilen ve analiz edilemeyen toplam 101 kare).
Bu koşulda adaylar fiilen saniyede ~1,35 kare gönderebildi. Gecikme tablosu ulaşan karelerin gecikmesi, yani bu
koşulda yük planlanandan düşük; gecikmeyle birlikte okunmalı.

### Darboğaz: vision işçileri

50 adayda vision'ın işlemci kullanımı ortalama 317–371 %, en çok 429 %. 4 işçi × 1 onnxruntime iş parçacığıyla
vision ancak ~4 çekirdek kullanabiliyor; Docker'a verilen 8 çekirdeğin yarısı boştaydı (API ortalama ≤ %61, en çok %97; PostgreSQL
en çok %58). 50 aday / 2 kare/sn'de sınır vision'ın işçi sayısı. D1'in teorik hesabı (50 adaya 4 işçi, K-28) 1 kare/sn için
tutuyor, 2 kare/sn için tutmuyor. İşçi sayısını değiştirmek bu kartın kapsamı dışında; ölçüm K-55'teki sabit
yapılandırmayla yapıldı.

## Saat farkı

Gecikme iki bilgisayarın saatini birlikte kullanıyor (gönderim Locust'ta, `received_at` sunucuda). Ölçülen fark
(`w32tm /stripchart`, sunucunun NTP'sine) ölçümden önce +144,5 ms, sonra +94,8 ms. `saat_farki.csv`'de bunların
yanında kurulum ve denetim sırasında alınan `kontrol` satırları da var; analiz yalnızca `olcum-oncesi` ve
`olcum-sonrasi` satırlarını kullanıyor. İlk iki `kontrol` satırı (−91,0 ve −65,3 ms) bir gün önce telefon
hotspot'unda, sunucunun ağ ayarı bitmeden alındı; ölçüm ortamını yansıtmıyor.

İlk analiz iki ölçümün ortalamasını (119,7 ms) bütün koşulara uyguladı. Ölçülebilir 10 683 olaydan 1 429'u (%13)
hiçbir kareyle eşleşmedi. Eşleşmeyenler 10 adayda %44–48, 50 adayda %2–4'tü ve hepsi bir sonraki karenin gönderiminden
0–50 ms önceye düşüyordu. Yani düzeltme gece boyunca 50 ms'ye kadar fazlaydı. Düşük yükte gerçek gecikme bu
hata kadar küçük olduğundan, en hızlı olaylar ölçümün dışında kalıyor ve ortalama yanlı çıkıyordu.

Düzeltme (K-55) iki adımda:

1. Her olay, onu tamamlayan isteğin işlenmesi sırasında yazılıyor. Doğru saat farkında kayıt anı o isteğin
   gönderim–yanıt aralığına düşer.
2. `analiz.py --saat-farki-kosu` her koşu için, ölçülen farkın ±250 ms çevresinde, olayların en çoğunun bu
   aralığa düştüğü bandı arıyor ve ortasını kullanıyor.

Sonuçlar:

- 60 koşunun hepsinde **olayların tamamı** tek bir bantta tutarlı: 10 680 / 10 680 eşleşti. Bu, kestirimin kendi
  ölçütü (band zaten eşleşmeyi en çoğa çıkaran fark); bağımsız bir sağlama değil, yalnızca olayların hepsinin tek
  bir farkla açıklanabildiğini gösteriyor. Asıl sağlama, aşağıdaki uç noktalarda `w32tm` ölçümleriyle uyum.
- Band genişliği 14–38 ms (medyan 23); belirsizlik en çok ±19 ms, medyan ±12 ms.
- Kestirilen fark gece boyunca düzgün bir eğri çiziyor: 136 → 56 → 100 ms. Uçları ölçülen değerlerle tutarlı
  (ilk koşu bandı 129–143, ölçülen 144,5; son koşu bandı 86–113, ölçülen 94,8).

![Saat farkı](saat_farki.png)

Saatten bağımsız sağlama: olay isteğin yanıtından önce yazıldığından gecikmenin üst sınırı kare yanıt süresi. Tablodaki
p95 gecikmeler kare yanıtının p95'iyle aynı düzeyde.

Tek ortalamayla bulunan değerler (karşılaştırma için):

| Koşul | 10/1 | 10/2 | 25/1 | 25/2 | 50/1 | 50/2 |
|---|---|---|---|---|---|---|
| Ort. gecikme (ms) | 54 | 52 | 71 | 91 | 249 | 456 |
| Eşleşen olay | %56 | %52 | %72 | %86 | %96 | %98 |

Sonuçların yönü ve testlerin anlamlılığı iki yöntemde de aynı.

## Sapmalar ve sınırlılıklar

- **7 video (plan 10).** P90 ve P91'in netliği bütün videoda doğrulama eşiğinin (20) altında (9–13 ve 2–9). P94'ün ilk
  29 sn'sinde yalnızca 3 kare eşiği geçiyor. Üçü ölçümden çıkarıldı (ekibin şifreli kasasında ayrı klasörde). Eşik
  düşürülmedi. Ölçüm P92, P93, P95–P99 ile yapıldı. 50 aday 7 videoyu paylaşıyor, aynı videoyu kullananlar 30 sn
  kaymayla başlıyor (K-55).
- **Saat farkı.** Yukarıdaki kestirim farkın 5 dk'lık koşu boyunca sabit olduğunu varsayıyor. Komşu koşular arasında
  (~7,5 dk arayla) fark gecenin başında en çok 20 ms, sonra en çok 12 ms değişiyor; koşu içindeki kayma
  birkaç ms. Bandın ortası, en hızlı olayın gecikmesini band
  yarı genişliği kadar (~10 ms) kabul ediyor; mutlak gecikmede ±10–20 ms belirsizlik var. Koşullar arası farklar
  (50–400 ms) bunun çok üstünde.
- **Kablosuz ağ.** Ölçüm ev Wi-Fi'ında yapıldı; ağ gecikmesi ölçülen gecikmenin içinde. 10 adaylık koşuların gece
  boyunca tutarlı olması (ort. gecikmede ss 7 ms) ağın kayda değer bir oynama getirmediğini gösteriyor.
- **50 aday / 2 kare/sn'de planlanan yük uygulanamadı** (%67). Bu koşulun gecikmesi saniyede ~1,35 karelik fiilî
  yükte ölçüldü.
- **Locust bilgisayarının işlemcisi ölçülmedi.** Yükü üreten taraf darboğaz olsaydı gönderim gecikirdi. Videolar
  Locust açılırken bir kez belleğe çözülüyor, gönderim yalnızca hazır JPEG'i ve ses parçasını yolluyor. Darboğazın
  sunucuda olduğunu vision'ın işlemci kullanımının 4 işçinin sınırına dayanması (50 adayda ort. %317–371, en çok %429) gösteriyor.
- K-55'teki diğer sınırlılıklar: ajan sinyali, tarayıcı olayları ve cevap gönderimi yükte yok; ses WebM/Opus.
