# Deney 2 sonuçları (D7, H2)

Kurallar ve tanımlar: [README](README.md) "D7'ye notlar", MIMARI-KARARLAR K-61. Recall, precision ve F1 senaryolu oturumlardan; saatlik yanlış alarm temiz oturumlardan. Eşleştirme ±2 sn, bire bir. GA: %95 güven aralığı (oranlarda Wilson, saatlik yanlış alarmda Poisson kesin). H2 kararı nokta tahminine göre.

## Kapsam

- Gönüllü: 46 (hedef 50); ikinci etiketleme 20 oturum (%22).
- Senaryolu oturum: 46; temiz oturum: 46 (3,83 saat).
- Etiket kaynağı: `_etiket.csv` 20 oturum, `_etiket_1.csv` 72 oturum.

## H2

| Ölçüt | Hedef | Değer | %95 GA | n | Karar |
| --- | ---: | ---: | ---: | ---: | ---: |
| FACE_MISSING recall | > 0,85 | 0,99 | [0,94; 1,00] | 87/88 | geçti |
| MULTIPLE_FACES recall | > 0,85 | 0,88 | [0,80; 0,93] | 82/93 | geçti |
| GAZE_AWAY (≥ 5 sn) recall | > 0,75 | 0,48 | [0,38; 0,58] | 43/90 | geçmedi |
| PHONE recall | > 0,85 | 0,81 | [0,72; 0,88] | 73/90 | geçmedi |
| SPEECH recall | > 0,85 | 0,92 | [0,85; 0,96] | 86/93 | geçti |
| Temiz oturumlarda yanlış alarm / saat | < 2 | 26,40 | [21,50; 32,08] | 101 / 3,83 sa | geçmedi |

## Olay türü başına (senaryolu oturumlar)

| Tür | Etiket | TP | FN | FP | Bölünme | Recall | %95 GA | Precision | %95 GA | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| FACE_MISSING | 88 | 87 | 1 | 62 | 0 | 0,99 | [0,94; 1,00] | 0,58 | [0,50; 0,66] | 0,73 |
| MULTIPLE_FACES | 93 | 82 | 11 | 9 | 0 | 0,88 | [0,80; 0,93] | 0,90 | [0,82; 0,95] | 0,89 |
| GAZE_AWAY | 92 | 43 | 49 | 21 | 0 | 0,47 | [0,37; 0,57] | 0,67 | [0,55; 0,77] | 0,55 |
| PHONE | 90 | 73 | 17 | 28 | 0 | 0,81 | [0,72; 0,88] | 0,72 | [0,63; 0,80] | 0,76 |
| SPEECH | 93 | 86 | 7 | 50 | 11 | 0,92 | [0,85; 0,96] | 0,63 | [0,55; 0,71] | 0,75 |
| GAZE_AWAY (≥ 5 sn) | 90 | 43 | 47 | – | – | 0,48 | [0,38; 0,58] | – | – | – |
| SPEECH_WHISPER (fısıltı) | 92 | 36 | 56 | – | – | 0,39 | [0,30; 0,49] | – | – | – |
| SPEECH + fısıltı (bilgi) | 185 | 122 | 63 | 50 | 11 | 0,66 | [0,59; 0,72] | 0,71 | [0,64; 0,77] | 0,68 |

Fısıltı: sistemin SPEECH olayları önce SPEECH etiketleriyle, artanlar SPEECH_WHISPER etiketleriyle eşleştirilir. Fısıltıyı yakalayan SPEECH olayı yanlış alarm değildir ama H2'nin SPEECH recall'una girmez. Bölünme: aynı etikete denk gelen ek SPEECH bölümü (yanlış alarm sayılmaz).

## Temiz oturumlarda yanlış alarm

| Tür | Yanlış alarm | Saatte | %95 GA |
| --- | ---: | ---: | ---: |
| FACE_MISSING | 6 | 1,57 | [0,58; 3,41] |
| MULTIPLE_FACES | 0 | 0,00 | [0,00; 0,96] |
| GAZE_AWAY | 28 | 7,32 | [4,86; 10,58] |
| PHONE | 14 | 3,66 | [2,00; 6,14] |
| SPEECH | 53 | 13,85 | [10,38; 18,12] |
| Toplam | 101 | 26,40 | [21,50; 32,08] |

Temiz oturumlardaki etiketli gerçek olaylar (yanlış alarm sayılmadı): FACE_MISSING 12, GAZE_AWAY 42, SPEECH 13, SPEECH_WHISPER 1.

## Duyarlılık: bölünme kuralı bütün türlerde

Ana sonuçlarda bölünme kuralı yalnızca SPEECH'te (README D7 notu 2). Aşağıda aynı kural bütün türlere uygulandığında yanlış alarm ve precision.

| Tür | FP (ana) | FP (hepsi) | Bölünme (hepsi) | Precision (ana) | Precision (hepsi) | Yanlış alarm/sa (ana) | Yanlış alarm/sa (hepsi) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| FACE_MISSING | 62 | 61 | 1 | 0,58 | 0,59 | 1,57 | 1,31 |
| MULTIPLE_FACES | 9 | 5 | 4 | 0,90 | 0,94 | 0,00 | 0,00 |
| GAZE_AWAY | 21 | 21 | 0 | 0,67 | 0,67 | 7,32 | 6,53 |
| PHONE | 28 | 25 | 3 | 0,72 | 0,74 | 3,66 | 3,66 |
| SPEECH | 50 | 50 | 11 | 0,63 | 0,63 | 13,85 | 13,85 |
| Toplam (temiz, saatte) |  |  |  |  |  | 26,40 | 25,36 |

## Tür karışması

Bir etiketle örtüşen (±2 sn) başka türden sistem olayları: etiket sayısı (parantez içinde o etiket kendi türünde kaçırıldıysa). Ör. baş dönükken FACE_MISSING, yüze yakın telefonda FACE_MISSING.

| Etiket \ Sistem | FACE_MISSING | GAZE_AWAY | MULTIPLE_FACES | PHONE | SPEECH |
| --- | ---: | ---: | ---: | ---: | ---: |
| FACE_MISSING | 0 | 1 (0) | 0 | 0 | 1 (0) |
| MULTIPLE_FACES | 1 (1) | 6 (1) | 0 | 2 (0) | 8 (1) |
| GAZE_AWAY | 35 (28) | 0 | 1 (1) | 2 (1) | 3 (0) |
| PHONE | 29 (5) | 0 | 1 (0) | 0 | 5 (1) |
| SPEECH | 0 | 2 (0) | 0 | 2 (0) | 0 |
| SPEECH_WHISPER | 0 | 4 (2) | 0 | 2 (0) | 0 |

## Etiketçiler arası uyum

İkinci etiketçi 10 gönüllünün 20 oturumunu bağımsız etiketledi; genel kappa 0,93. Uyum ±2 sn eşleşmeyle, kappa 1 sn'lik dilimlerde hesaplandı. Uyuşmayan yerler iki etiketçi tarafından birlikte ele alındı; analizde birinci etiketçinin etiketlerinin esas alınmasına karar verildi.

| Tür | Uyum | Kappa |
| --- | ---: | ---: |
| FACE_MISSING | 0,93 | 0,92 |
| MULTIPLE_FACES | 1,00 | 0,96 |
| GAZE_AWAY | 0,92 | 0,91 |
| PHONE | 1,00 | 0,96 |
| SPEECH | 0,98 | 0,94 |
| SPEECH_WHISPER | 0,98 | 0,89 |
| Toplam | 0,96 | 0,93 |
