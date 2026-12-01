"""Deney 3'ün (A6, H3) sabitleri ve koşu planı.

Kart: 10, 25 ve 50 aday × saniyede 1 ve 2 kare; her koşul 10 tekrar, her tekrar 5 dakika.
"""

from __future__ import annotations

import os
import random
from dataclasses import dataclass

ADAY_SAYILARI = (10, 25, 50)
KARE_HIZLARI = (1, 2)
TEKRAR = 10
OLCUM_SN = 300

# Sanal adayların e-postası DevDataSeeder.LoadTestEmail ile aynı olmalı (api, K-55).
ADAY_EPOSTA_BICIMI = "deney{:02d}@aiguard.local"
VARSAYILAN_YONETICI = "admin@aiguard.local"


def aday_epostasi(sira: int) -> str:
    """1'den başlayan sıra: deney01@aiguard.local …"""
    if sira < 1:
        raise ValueError("sıra 1'den başlar")
    return ADAY_EPOSTA_BICIMI.format(sira)


def video_indeksi(sira: int, video_sayisi: int) -> int:
    """Aday i her koşuda aynı videoyu kullanıyor; 50 aday 10 videoyu sırayla paylaşıyor."""
    if video_sayisi < 1:
        raise ValueError("en az bir video gerekli")
    return (sira - 1) % video_sayisi


def sifre() -> str:
    """Sanal adayların ve yöneticinin şifresi (Seed:DefaultPassword). Koda ve komut satırına yazılmıyor."""
    deger = os.environ.get("DENEY3_SIFRE")
    if not deger:
        raise SystemExit("DENEY3_SIFRE ortam değişkeni tanımlı değil (API'deki Seed:DefaultPassword).")
    return deger


def yonetici_epostasi() -> str:
    return os.environ.get("DENEY3_YONETICI", VARSAYILAN_YONETICI)


@dataclass(frozen=True)
class Kosu:
    sira: int
    aday: int
    kare_hizi: int
    tekrar: int

    @property
    def ad(self) -> str:
        return f"{self.sira:02d}_a{self.aday}_k{self.kare_hizi}_t{self.tekrar:02d}"


def kosu_plani(tekrar: int = TEKRAR, tohum: int = 3) -> list[Kosu]:
    """Bütün koşular, sabit tohumla karıştırılmış sırada.

    Koşullar art arda değil karışık çalışıyor: ısınma, önbellek ya da gün içindeki ağ yükü bir koşulu
    sistematik olarak etkilemesin. Tohum sabit olduğu için sıra her seferinde aynı ve sonuçlara yazılıyor.
    """
    kosular = [(a, k, t) for t in range(1, tekrar + 1) for a in ADAY_SAYILARI for k in KARE_HIZLARI]
    random.Random(tohum).shuffle(kosular)
    return [Kosu(i, a, k, t) for i, (a, k, t) in enumerate(kosular, start=1)]
