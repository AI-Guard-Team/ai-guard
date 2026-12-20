"""Sanal adayın kare zamanlaması (A6). Locust'tan bağımsız; testlerde doğrudan sınanıyor.

Tarayıcı (web/src/features/exam/mediaMonitor.ts) kareyi sabit aralıklı bir zamanlayıcıyla alıyor; önceki kare
henüz yanıtlanmadıysa o tik atlanıyor. Böylece sunucu yavaşlayınca kare hızı kendiliğinden düşüyor (K-45).
Sanal aday aynı kuralı izliyor; atlanan tikler "işlenemeyen kare" sayılıyor.
"""

from __future__ import annotations

import math

# Aynı videoyu paylaşan adaylar videonun farklı yerinden başlıyor; aynı anda aynı kareyi göndermesinler.
KAYMA_SN = 30


def baslangic_karesi(sira: int, video_sayisi: int, kare_hizi: int, kayma_sn: int = KAYMA_SN) -> int:
    """Aday i'nin ölçümde göndereceği ilk karenin videodaki sırası."""
    tur = (sira - 1) // video_sayisi  # bu videoyu kaçıncı kullanan aday
    return tur * kayma_sn * kare_hizi


def gerekli_sure_sn(aday_sayisi: int, video_sayisi: int, olcum_sn: int, kayma_sn: int = KAYMA_SN) -> int:
    """Belleğe alınacak video süresi: en geç başlayan adayın ölçüm sonuna kadar (kısa video başa sarıyor)."""
    en_cok_tur = max(0, math.ceil(aday_sayisi / video_sayisi) - 1)
    return en_cok_tur * kayma_sn + olcum_sn + 10


def sonraki_tik(baslangic: float, aralik: float, simdi: float) -> int:
    """`simdi`den sonraki ilk tikin sırası. Yanıt bir tiki geçtiyse o tik atlanmış olur."""
    return math.floor((simdi - baslangic) / aralik + 1e-9) + 1


def tik_sayisi(baslangic: float, aralik: float, bitis: float) -> int:
    """[baslangic, bitis) aralığındaki tik sayısı: aday hiç beklemeseydi gönderilecek kare."""
    return max(0, math.ceil((bitis - baslangic) / aralik - 1e-9))
