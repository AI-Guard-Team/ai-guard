# Deney 1 (D6): CelebA-Spoof test alt kümesi sonuçları

*2026-12-19 · `vision/deney1/report.py` ile üretildi; elle düzenlemeyin, betiği yeniden çalıştırın. Skor dosyası: `skorlar.csv` (67170 görüntü). Eşik 0,500 (`config.yaml`, `verify.liveness_threshold`). Yöntem: [README](README.md).*

## H1

> H1: Normal iç mekân aydınlatmasında canlılık tespitinin ortalama sınıflandırma hata oranı (ACER) %10'un altındadır; düşük ışıkta hata oranı anlamlı biçimde artar.

1. kısım: normal ışıkta (CelebA-Spoof `Normal`) ACER < %10. 2. kısım: kartın üç saldırı grubu birlikte, `Normal` ile `Dark` arasında APCER farkı (α = 0,05) ve düşük ışıkta daha yüksek.

| Değerlendirme | ACER (Normal) | 1. kısım | APCER Normal → Dark | Test | 2. kısım | H1 |
|---|---|---|---|---|---|---|
| ISO tarzı (birincil) | %23,86 | sağlanmadı | %30,74 → %11,42 | ki-kare (Yates düzeltmeli), p = < 0,0001 | sağlanmadı | **doğrulanmadı** |
| Sistem düzeyi (ikincil) | %29,04 | sağlanmadı | %29,21 → %10,51 | ki-kare (Yates düzeltmeli), p = < 0,0001 | sağlanmadı | **doğrulanmadı** |

Canlı görüntülerde ışık etiketi yok; normal ışıktaki ACER'in BPCER'i tüm canlı görüntülerden hesaplandı.

## 1. Kartın saldırı grupları ve ACER (tüm ışık koşulları)

|  | ISO: hata/N | Oran | %95 Wilson | Sistem: hata/N | Oran | %95 Wilson |
|---|---|---|---|---|---|---|
| Basılı fotoğraf (Photo, Poster, A4) (APCER) | 4297/13973 | %30,75 | %29,99 – %31,52 | 4297/15104 | %28,45 | %27,74 – %29,17 |
| Telefon ekranı (Phone) (APCER) | 253/4326 | %5,85 | %5,19 – %6,59 | 253/4483 | %5,64 | %5,01 – %6,36 |
| Dizüstü ekranı (PC) (APCER) | 2447/6247 | %39,17 | %37,97 – %40,39 | 2447/6477 | %37,78 | %36,61 – %38,97 |
| Canlı (BPCER) | 1484/17364 | %8,55 | %8,14 – %8,97 | 4043/19923 | %20,29 | %19,74 – %20,86 |
| **En büyük APCER** |  | %39,17 |  |  | %37,78 |  |
| **ACER** |  | %23,86 |  |  | %29,04 |  |

## 2. Ham saldırı türleri (ISO tarzı)

Canlı satırında oran BPCER, diğerlerinde APCER. FTA: yüzü bulunamayan, birden fazla yüzlü, çözülemeyen ya da servisin 1 MiB'lık kare sınırını aşan (VALIDATION_ERROR) görüntülerin oranı (oranın paydasına girmez).

| Kod | Tür | Kartın grubu | N | Yüz bulunan | FTA | Hata/N | Oran (eşik) | %95 Wilson | Oran (test.py argmax) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | Live | — | 19923 | 17364 | %12,84 | 1484/17364 | %8,55 | %8,14 – %8,97 | %7,96 |
| 1 | Photo | Basılı fotoğraf | 3600 | 3577 | %0,64 | 361/3577 | %10,09 | %9,15 – %11,12 | %12,33 |
| 2 | Poster | Basılı fotoğraf | 5421 | 5187 | %4,32 | 2138/5187 | %41,22 | %39,89 – %42,56 | %45,77 |
| 3 | A4 | Basılı fotoğraf | 6083 | 5209 | %14,37 | 1798/5209 | %34,52 | %33,24 – %35,82 | %38,89 |
| 4 | Face Mask | kart dışı | 4287 | 4148 | %3,24 | 1680/4148 | %40,50 | %39,02 – %42,00 | %42,86 |
| 5 | Upper Body Mask | kart dışı | 6097 | 6053 | %0,72 | 5022/6053 | %82,97 | %82,00 – %83,89 | %83,53 |
| 6 | Region Mask | kart dışı | 3530 | 3471 | %1,67 | 2958/3471 | %85,22 | %84,00 – %86,36 | %86,69 |
| 7 | PC | Dizüstü ekranı | 6477 | 6247 | %3,55 | 2447/6247 | %39,17 | %37,97 – %40,39 | %39,86 |
| 8 | Pad | kart dışı | 3659 | 3620 | %1,07 | 195/3620 | %5,39 | %4,70 – %6,17 | %5,75 |
| 9 | Phone | Telefon ekranı | 4483 | 4326 | %3,50 | 253/4326 | %5,85 | %5,19 – %6,59 | %6,03 |
| 10 | 3D Mask | kart dışı | 3610 | 3057 | %15,32 | 2828/3057 | %92,51 | %91,52 – %93,39 | %93,59 |

## 3. Yakalanamayan görüntüler

| Sınıf | N | OK | NO_FACE | MULTIPLE_FACES | INVALID_IMAGE | VALIDATION_ERROR | FTA | %95 Wilson |
|---|---|---|---|---|---|---|---|---|
| Canlı | 19923 | 17364 | 437 | 93 | 0 | 2029 | %12,84 | %12,39 – %13,32 |
| Basılı fotoğraf (Photo, Poster, A4) | 15104 | 13973 | 914 | 217 | 0 | 0 | %7,49 | %7,08 – %7,92 |
| Telefon ekranı (Phone) | 4483 | 4326 | 144 | 13 | 0 | 0 | %3,50 | %3,00 – %4,08 |
| Dizüstü ekranı (PC) | 6477 | 6247 | 214 | 16 | 0 | 0 | %3,55 | %3,13 – %4,03 |
| Tablet (Pad), kart dışı | 3659 | 3620 | 29 | 10 | 0 | 0 | %1,07 | %0,78 – %1,45 |
| Kâğıt maskeler (Face, Upper Body, Region Mask), kart dışı | 13914 | 13672 | 226 | 16 | 0 | 0 | %1,74 | %1,53 – %1,97 |
| 3D maske, kart dışı | 3610 | 3057 | 516 | 37 | 0 | 0 | %15,32 | %14,18 – %16,53 |

## 4. Işık koşulları

Kartın üç saldırı grubu, ISO tarzı. Işık kodları 1–4: Normal, Strong, Back, Dark; dağılım makaledeki oranlarla tutarlı (README).

| Işık | Basılı | Telefon | Dizüstü | Toplu hata/N | Toplu APCER | %95 Wilson | ACER |
|---|---|---|---|---|---|---|---|
| Normal | %32,21 | %0,71 | %39,17 | 5841/19002 | %30,74 | %30,09 – %31,40 | %23,86 |
| Strong | %34,48 | %0,45 | — | 713/2952 | %24,15 | %22,64 – %25,73 | — |
| Back | %19,60 | %31,84 | — | 253/928 | %27,26 | %24,50 – %30,22 | — |
| Dark | %13,10 | %8,28 | — | 190/1664 | %11,42 | %9,98 – %13,04 | — |

Testler (satırlar: hata/N, koşul sırasıyla):

| Test | Tablo | Yöntem | χ² | sd | p | En küçük beklenen | Sonuç |
|---|---|---|---|---|---|---|---|
| Birincil: Normal–Dark, üç grup birlikte | 5841/19002 / 190/1664 | ki-kare (Yates düzeltmeli) | 275,422 | 1 | < 0,0001 | 485,6 | anlamlı |
| Birincil, sistem düzeyi: Normal–Dark, üç grup birlikte | 5841/19998 / 190/1807 | ki-kare (Yates düzeltmeli) | 288,494 | 1 | < 0,0001 | 499,8 | anlamlı |
| İkincil: 4 düzey (Normal, Strong, Back, Dark) | 5841/19002 / 713/2952 / 253/928 / 190/1664 | ki-kare | 313,042 | 3 | < 0,0001 | 264,5 | anlamlı |
| Bilgi: Normal–Dark, basılı fotoğraf | 3378/10486 / 142/1084 | ki-kare (Yates düzeltmeli) | 168,677 | 1 | < 0,0001 | 329,8 | anlamlı |
| Bilgi: Normal–Dark, telefon ekranı | 16/2269 / 48/580 | ki-kare (Yates düzeltmeli) | 117,142 | 1 | < 0,0001 | 13,0 | anlamlı |
| Bilgi: Normal–Dark, dizüstü ekranı | 2447/6247 / 0/0 | tanımsız (boş koşul ya da tüm sonuçlar aynı) | — | — | — | — | — |

## 5. Skor dağılımı (yüzü bulunan görüntüler)

Ara bölge: 1/3 ≤ skor < 0,500. Bu bölgede test.py'nin argmax kararı iki sahte sınıfın dağılımına bağlı; servis bu bölgeyi sahte sayıyor (K-29).

| Sınıf | n | p25 | Medyan | p75 | Ara bölge | Eşik ile argmax farklı |
|---|---|---|---|---|---|---|
| Canlı | 17364 | 0,895 | 0,990 | 0,999 | 570 | 102 |
| Basılı fotoğraf (Photo, Poster, A4) | 13973 | 0,012 | 0,223 | 0,610 | 1646 | 544 |
| Telefon ekranı (Phone) | 4326 | 0,000 | 0,000 | 0,012 | 131 | 8 |
| Dizüstü ekranı (PC) | 6247 | 0,067 | 0,341 | 0,724 | 702 | 43 |
| Tablet (Pad), kart dışı | 3620 | 0,000 | 0,006 | 0,072 | 176 | 13 |
| Kâğıt maskeler (Face, Upper Body, Region Mask), kart dışı | 13672 | 0,419 | 0,816 | 0,967 | 1022 | 183 |
| 3D maske, kart dışı | 3057 | 0,840 | 0,974 | 0,996 | 115 | 33 |

## Notlar

- %95 Wilson aralığı sunumların bağımsız olduğunu varsayar; CelebA-Spoof'ta aynı kişinin birden fazla görüntüsü var, aralıklar belirsizliği olduğundan dar gösterebilir.
- ACER bir oran olmadığı için aralığı verilmedi.
- Kaynak veri seti sonuçları ekip kayıtlarının sonuçlarından ayrı raporlanır.
