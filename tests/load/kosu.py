"""Deney 3'ün bütün koşuları (A6): 3 aday sayısı × 2 kare hızı × 10 tekrar = 60 koşu, karışık sırada.

    python kosu.py --api http://SUNUCU:8080 --videolar D:/deney2/videolar --sonuclar sonuclar

Her koşu için yeni sınav açılır (adayın bir sınavda tek oturum hakkı var), Locust ayrı süreçte çalışır, sonuçlar
`sonuclar/<sıra>_a<aday>_k<kare>_t<tekrar>/` klasörüne yazılır. Yarıda kalırsa aynı komut kaldığı yerden sürer:
`kosu.json`'u olan koşu atlanır. Şifre DENEY3_SIFRE ortam değişkeninden.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import deney
import hazirla

BURASI = Path(__file__).parent
PLAN_TOHUMU = 3


@dataclass(frozen=True)
class Ayarlar:
    api: str
    videolar: Path
    sonuclar: Path
    olcum_sn: int = deney.OLCUM_SN
    hazirlik_sn: int = 240
    bekleme_sn: int = 30
    ses_bicimi: str = "webm"


def locust_komutu(kosu: deney.Kosu, sinav_id: str, ayar: Ayarlar, klasor: Path) -> list[str]:
    # Koşunun üst sınırı: hazırlık + ölçüm + teslim payı. Locust normalde bütün adaylar teslim edince kendisi kapanıyor.
    sure = ayar.hazirlik_sn + ayar.olcum_sn + 120
    return [
        sys.executable, "-m", "locust", "-f", str(BURASI / "locustfile.py"),
        "--headless", "--only-summary",
        "-u", str(kosu.aday), "-r", str(min(kosu.aday, 10)), "--run-time", f"{sure}s",
        "--host", ayar.api,
        "--sinav-id", sinav_id, "--kare-hizi", str(kosu.kare_hizi), "--videolar", str(ayar.videolar),
        "--olcum-sn", str(ayar.olcum_sn), "--hazirlik-sn", str(ayar.hazirlik_sn), "--ses-bicimi", ayar.ses_bicimi,
        "--cikti", str(klasor), "--csv", str(klasor / "locust"),
    ]  # fmt: skip


def kosuyu_calistir(
    kosu: deney.Kosu,
    ayar: Ayarlar,
    calistir: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    sinav_ac: Callable[[str, int, str], str] = hazirla.sinav_hazirla,
) -> dict:
    klasor = ayar.sonuclar / kosu.ad
    klasor.mkdir(parents=True, exist_ok=True)
    ad = f"Deney 3 · {kosu.aday} aday · {kosu.kare_hizi} kare/sn · tekrar {kosu.tekrar} · koşu {kosu.sira}"
    sinav_id = sinav_ac(ayar.api, kosu.aday, ad)
    baslama = time.time()
    sonuc = calistir(locust_komutu(kosu, sinav_id, ayar, klasor), cwd=BURASI, check=False)
    ozet = {
        **asdict(kosu),
        "ad": kosu.ad,
        "sinav_id": sinav_id,
        "baslama": baslama,
        "bitis": time.time(),
        "cikis_kodu": sonuc.returncode,
        "plan_tohumu": PLAN_TOHUMU,
    }
    # En son yazılıyor: bu dosya varsa koşu tamamlanmış sayılıyor.
    (klasor / "kosu.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
    return ozet


def plani_yaz(plan: list[deney.Kosu], klasor: Path) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    with open(klasor / "plan.csv", "w", newline="", encoding="utf-8") as dosya:
        yazici = csv.writer(dosya)
        yazici.writerow(["sira", "aday", "kare_hizi", "tekrar", "ad"])
        yazici.writerows([k.sira, k.aday, k.kare_hizi, k.tekrar, k.ad] for k in plan)


def hepsini_calistir(ayar: Ayarlar, plan: list[deney.Kosu], **kw) -> list[dict]:
    plani_yaz(plan, ayar.sonuclar)
    yapilan = []
    for kosu in plan:
        if (ayar.sonuclar / kosu.ad / "kosu.json").exists():
            print(f"{kosu.ad}: daha önce yapılmış, atlandı")
            continue
        if yapilan:
            # Önceki koşunun teslim ve kapanış işleri (olay yazımı, temizlik turu) bitsin; koşular birbirini etkilemesin.
            time.sleep(ayar.bekleme_sn)
        print(f"{kosu.ad}: başlıyor ({kosu.aday} aday, {kosu.kare_hizi} kare/sn)")
        ozet = kosuyu_calistir(kosu, ayar, **kw)
        print(f"{kosu.ad}: bitti (çıkış kodu {ozet['cikis_kodu']})")
        yapilan.append(ozet)
    return yapilan


def main(argv: list[str] | None = None) -> None:
    ayristirici = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayristirici.add_argument("--api", required=True)
    ayristirici.add_argument("--videolar", required=True, type=Path)
    ayristirici.add_argument("--sonuclar", type=Path, default=BURASI / "sonuclar")
    ayristirici.add_argument("--tekrar", type=int, default=deney.TEKRAR)
    ayristirici.add_argument("--olcum-sn", type=int, default=deney.OLCUM_SN)
    ayristirici.add_argument("--bekleme-sn", type=int, default=30)
    ayristirici.add_argument("--ses-bicimi", choices=["webm", "wav"], default="webm")
    ayristirici.add_argument("--sadece", help="Yalnızca bu koşu (ör. 01_a10_k2_t03); deneme için")
    arg = ayristirici.parse_args(argv)

    deney.sifre()  # yoksa koşu başlamadan dursun
    ayar = Ayarlar(
        arg.api, arg.videolar, arg.sonuclar, arg.olcum_sn, bekleme_sn=arg.bekleme_sn, ses_bicimi=arg.ses_bicimi
    )
    plan = deney.kosu_plani(arg.tekrar, PLAN_TOHUMU)
    if arg.sadece:
        plan = [k for k in plan if k.ad == arg.sadece]
        if not plan:
            raise SystemExit(f"{arg.sadece} planda yok (plan.csv).")
    hepsini_calistir(ayar, plan)


if __name__ == "__main__":
    main()
