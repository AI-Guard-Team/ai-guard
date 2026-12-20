from __future__ import annotations

import json
import subprocess
from pathlib import Path

import deney
import kosu


def _ayar(tmp_path: Path) -> kosu.Ayarlar:
    return kosu.Ayarlar("http://sunucu:8080", tmp_path / "videolar", tmp_path / "sonuclar", bekleme_sn=0)


def test_locust_komutu_kosulu_ve_ciktiyi_veriyor(tmp_path: Path) -> None:
    k = deney.Kosu(sira=7, aday=50, kare_hizi=2, tekrar=3)
    komut = kosu.locust_komutu(k, "sinav9", _ayar(tmp_path), tmp_path / "k")

    def deger(ad: str) -> str:
        return komut[komut.index(ad) + 1]

    assert (deger("-u"), deger("-r"), deger("--kare-hizi"), deger("--sinav-id")) == ("50", "10", "2", "sinav9")
    assert deger("--host") == "http://sunucu:8080"
    assert deger("--run-time") == f"{240 + 300 + 120}s"
    assert "--processes" not in komut  # hazır eşiği tek süreçte tutuluyor


def test_tamamlanan_kosu_atlaniyor_ve_kosu_json_yaziliyor(tmp_path: Path) -> None:
    ayar = _ayar(tmp_path)
    plan = deney.kosu_plani(tekrar=1)
    # İlk koşu daha önce yapılmış.
    (ayar.sonuclar / plan[0].ad).mkdir(parents=True)
    (ayar.sonuclar / plan[0].ad / "kosu.json").write_text("{}", encoding="utf-8")

    acilan: list[tuple[int, str]] = []
    calisan: list[list[str]] = []

    def sinav_ac(api: str, aday: int, ad: str) -> str:
        acilan.append((aday, ad))
        return f"sinav{len(acilan)}"

    def calistir(komut: list[str], **_) -> subprocess.CompletedProcess:
        calisan.append(komut)
        return subprocess.CompletedProcess(komut, 0)

    yapilan = kosu.hepsini_calistir(ayar, plan, calistir=calistir, sinav_ac=sinav_ac)

    assert len(yapilan) == len(plan) - 1 == 5
    assert [a for a, _ in acilan] == [k.aday for k in plan[1:]]
    ozet = json.loads((ayar.sonuclar / plan[1].ad / "kosu.json").read_text(encoding="utf-8"))
    assert (ozet["sinav_id"], ozet["aday"], ozet["cikis_kodu"]) == ("sinav1", plan[1].aday, 0)
    assert ozet["bitis"] >= ozet["baslama"]
    assert (ayar.sonuclar / "plan.csv").read_text(encoding="utf-8").count("\n") == 7  # başlık + 6
