"""Deney 3 hazırlığı (A6). Locust makinesinden çalışır; API'ye yalnızca uçlarından erişir.

    # Bir kez: sanal adayların biyometrik rızası ve kayıt fotoğrafı (fotoğrafı yönetici yüklüyor, K-27)
    python hazirla.py adaylar --api http://SUNUCU:8080 --videolar D:/deney2/videolar --adaylar 50

    # Her koşu için (kosu.py kendisi çağırıyor): sınav, soru ve atamalar; sınav kimliğini yazar
    python hazirla.py sinav --api http://SUNUCU:8080 --adaylar 25 --ad "Deney 3 · 25 aday · 2 kare/sn · t03"

Şifre DENEY3_SIFRE ortam değişkeninden (API'deki Seed:DefaultPassword); yönetici DENEY3_YONETICI (varsayılan
admin@aiguard.local). Sanal adaylar API'de Seed:LoadTestCandidates ile açılmış olmalı.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests

import deney
import kaynak
from istemci import ApiHatasi, Istemci

# Kayıt fotoğrafı için videonun başından denenen kare sayısı (saniyede bir). Aday kameraya bakarak başlıyor;
# ilk karelerde yüz tam görünmüyorsa (422) sıradaki deneniyor.
FOTO_DENEME = 10
# Sınavın süresi koşudan uzun olmalı: hazırlık + 5 dk ölçüm + teslim. Süre dolarsa oturum kendiliğinden kapanırdı.
SINAV_SURESI_DK = 15


def _yonetici(api: str) -> Istemci:
    yonetici = Istemci(requests.Session(), api)
    yonetici.giris(deney.yonetici_epostasi(), deney.sifre())
    return yonetici


def adaylari_hazirla(api: str, videolar: list[Path], aday_sayisi: int, yeniden: bool = False) -> None:
    yonetici = _yonetici(api)
    kayitli = {a["email"]: a for a in yonetici.adaylar()}

    for sira in range(1, aday_sayisi + 1):
        eposta = deney.aday_epostasi(sira)
        aday = kayitli.get(eposta)
        if aday is None:
            raise SystemExit(
                f"{eposta} yok. API'de Seed:LoadTestCandidates={aday_sayisi} (Docker: Seed__LoadTestCandidates) "
                "ayarlayıp API'yi yeniden başlatın."
            )

        # Rızayı aday kendisi veriyor (KVKK, K-27); fotoğraf rızadan sonra yüklenebiliyor.
        if not aday.get("biometricConsent"):
            kendisi = Istemci(requests.Session(), api)
            kendisi.giris(eposta, deney.sifre())
            kendisi.biyometrik_riza_ver()

        if aday.get("photoEnrolledAt") and not yeniden:
            print(f"{eposta}: hazır")
            continue

        video = videolar[deney.video_indeksi(sira, len(videolar))]
        adaylar = kaynak.video_kareleri(video, 1, sure_sn=FOTO_DENEME)
        for kare in adaylar:
            try:
                yonetici.kayit_fotografi_yukle(aday["id"], kare)
                print(f"{eposta}: kayıt fotoğrafı yüklendi ({video.name})")
                break
            except ApiHatasi as hata:
                if hata.durum != 422:
                    raise
        else:
            raise SystemExit(f"{eposta}: {video.name} ilk {FOTO_DENEME} sn'sinde tek ve net yüz bulunamadı.")


def sinav_hazirla(api: str, aday_sayisi: int, ad: str) -> str:
    """Koşunun sınavı: her koşuda yeni sınav, çünkü adayın bir sınavda tek oturum hakkı var (FR-08)."""
    yonetici = _yonetici(api)
    sinav_id = yonetici.sinav_olustur(ad, SINAV_SURESI_DK)
    yonetici.soru_ekle(sinav_id, 1)
    kayitli = {a["email"]: a["id"] for a in yonetici.adaylar()}
    for sira in range(1, aday_sayisi + 1):
        yonetici.aday_ata(sinav_id, kayitli[deney.aday_epostasi(sira)])
    return sinav_id


def main(argv: list[str] | None = None) -> None:
    ayristirici = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    alt = ayristirici.add_subparsers(dest="komut", required=True)

    a = alt.add_parser("adaylar", help="Sanal adayların rızası ve kayıt fotoğrafı (bir kez)")
    a.add_argument("--api", required=True)
    a.add_argument("--videolar", required=True, type=Path)
    a.add_argument("--adaylar", type=int, default=max(deney.ADAY_SAYILARI))
    a.add_argument("--yeniden", action="store_true", help="Kayıtlı fotoğrafı da yeniden yükle")

    s = alt.add_parser("sinav", help="Bir koşunun sınavı ve atamaları")
    s.add_argument("--api", required=True)
    s.add_argument("--adaylar", type=int, required=True)
    s.add_argument("--ad", required=True)

    arg = ayristirici.parse_args(argv)
    if arg.komut == "adaylar":
        adaylari_hazirla(arg.api, kaynak.videolari_bul(arg.videolar), arg.adaylar, arg.yeniden)
    else:
        print(sinav_hazirla(arg.api, arg.adaylar, arg.ad))


if __name__ == "__main__":
    try:
        main()
    except ApiHatasi as hata:
        sys.exit(str(hata))
