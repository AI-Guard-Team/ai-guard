"""Deney 3 (A6): sunucunun işlemci ve bellek kullanımını kaydeder. Sunucu bilgisayarda, deney boyunca açık kalır.

    # Docker Compose ile (Yağmur'un bilgisayarı)
    python kaynak_izle.py --kip docker --cikti sonuclar/kaynak.csv

    # Docker'sız kurulum
    python kaynak_izle.py --kip psutil --cikti sonuclar/kaynak.csv

Her satır: zaman (Unix sn), bileşen (api, vision, postgres, web, sistem), işlemci yüzdesi (100 = bir çekirdek), bellek
(MB). analiz.py koşuların ölçüm penceresine düşen satırları alır; iki bilgisayarın saati NTP ile eşit olmalı.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import time
from pathlib import Path

BIRIMLER = {"b": 1 / 2**20, "kib": 1 / 1024, "kb": 1 / 1024, "mib": 1, "mb": 1, "gib": 1024, "gb": 1024}


def bellek_mb(deger: str) -> float:
    """`docker stats`'taki "512.3MiB / 15.5GiB" ifadesinin kullanılan kısmı, MB."""
    eslesme = re.match(r"\s*([\d.]+)\s*([a-zA-Z]+)", deger.split("/")[0])
    if not eslesme:
        raise ValueError(f"bellek değeri anlaşılamadı: {deger!r}")
    sayi, birim = eslesme.groups()
    return float(sayi) * BIRIMLER[birim.lower()]


def bilesen(ad: str) -> str:
    """Kapsayıcı adından bileşen: `ai-guard-api-1` → api. Compose dışı adlar olduğu gibi."""
    for aday in ("vision", "postgres", "api", "web", "migrate"):
        if re.search(rf"(^|[-_]){aday}([-_]\d+)?$", ad):
            return aday
    return ad


def docker_satiri(satir: str) -> tuple[str, float, float]:
    veri = json.loads(satir)
    return bilesen(veri["Name"]), float(veri["CPUPerc"].rstrip("%")), bellek_mb(veri["MemUsage"])


def docker_olcumu() -> list[tuple[str, float, float]]:
    cikti = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{json .}}"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout
    return [docker_satiri(s) for s in cikti.splitlines() if s.strip()]


def surec_bileseni(ad: str, komut: list[str]) -> str | None:
    """Docker'sız kurulumda süreç → bileşen. Eşleşmeyen süreç sayılmıyor."""
    ad = ad.lower()
    birlesik = " ".join(komut).lower()
    if "aiguard.api" in birlesik or ad.startswith("aiguard.api"):
        return "api"
    if "uvicorn" in birlesik and ("app.main" in birlesik or "main:app" in birlesik):
        return "vision"
    if ad.startswith("postgres"):
        return "postgres"
    return None


class PsutilOlcer:
    def __init__(self) -> None:
        import psutil

        self.psutil = psutil
        self.surecler: dict[int, object] = {}
        psutil.cpu_percent(None)

    def olc(self) -> list[tuple[str, float, float]]:
        toplam: dict[str, list[float]] = {}
        for surec in self.psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                grup = surec_bileseni(surec.info["name"] or "", surec.info["cmdline"] or [])
                if grup is None:
                    continue
                # cpu_percent ilk çağrıda 0 döner; süreç nesnesi saklanınca sonraki ölçüm iki çağrı arasını veriyor.
                kayitli = self.surecler.setdefault(surec.pid, surec)
                cpu = kayitli.cpu_percent(None)
                bellek = kayitli.memory_info().rss / 2**20
            except (self.psutil.NoSuchProcess, self.psutil.AccessDenied):
                continue
            deger = toplam.setdefault(grup, [0.0, 0.0])
            deger[0] += cpu
            deger[1] += bellek
        sistem = ("sistem", self.psutil.cpu_percent(None), self.psutil.virtual_memory().used / 2**20)
        return [(g, round(c, 2), round(b, 1)) for g, (c, b) in toplam.items()] + [sistem]


def main(argv: list[str] | None = None) -> None:
    ayristirici = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayristirici.add_argument("--kip", choices=["docker", "psutil"], required=True)
    ayristirici.add_argument("--cikti", type=Path, required=True)
    ayristirici.add_argument("--aralik-sn", type=float, default=2.0)
    arg = ayristirici.parse_args(argv)

    olc = docker_olcumu if arg.kip == "docker" else PsutilOlcer().olc
    arg.cikti.parent.mkdir(parents=True, exist_ok=True)
    yeni = not arg.cikti.exists()
    with open(arg.cikti, "a", newline="", encoding="utf-8") as dosya:
        yazici = csv.writer(dosya)
        if yeni:
            yazici.writerow(["zaman", "bilesen", "cpu_yuzde", "bellek_mb"])
        print(f"{arg.cikti} dosyasına yazılıyor; durdurmak için Ctrl+C.")
        try:
            while True:
                an = time.time()
                for satir in olc():
                    yazici.writerow([round(an, 3), *satir])
                dosya.flush()
                time.sleep(max(0.0, arg.aralik_sn - (time.time() - an)))
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
