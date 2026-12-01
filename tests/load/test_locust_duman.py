"""locustfile.py duman testi: gerçek Locust, sahte API'ye karşı birkaç saniyelik koşu.

Sahte API yalnızca uç adlarını ve durum kodlarını taklit ediyor; amaç sanal adayın akışını (giriş → doğrulama →
kare/ses → teslim) ve çıktı dosyalarını sınamak, gecikme ölçmek değil.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

from test_kaynak import _sentetik_video

BURASI = Path(__file__).parent


class SahteApi(BaseHTTPRequestHandler):
    istekler: ClassVar[list[tuple[str, str]]] = []
    kilit = threading.Lock()

    def log_message(self, *args) -> None:  # test çıktısını kirletmesin
        pass

    def _yanit(self, durum: int, veri: object | None = None) -> None:
        govde = json.dumps(veri).encode() if veri is not None else b""
        self.send_response(durum)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    # Bu e-postayla giriş reddediliyor (kurulumda düşen aday senaryosu).
    reddedilen: ClassVar[str | None] = None

    def _kaydet(self) -> bytes:
        uzunluk = int(self.headers.get("Content-Length") or 0)
        govde = self.rfile.read(uzunluk)
        with self.kilit:
            SahteApi.istekler.append((self.command, self.path))
        return govde

    def do_GET(self) -> None:
        self._kaydet()
        if self.path.startswith("/api/consent-texts/"):
            self._yanit(200, {"version": "1.0"})
        else:
            self._yanit(200, {"state": "InProgress"})

    def do_POST(self) -> None:
        govde = self._kaydet()
        yol = self.path
        if yol == "/api/auth/login":
            if SahteApi.reddedilen and SahteApi.reddedilen.encode() in govde:
                self._yanit(401, {"title": "Giriş başarısız."})
            else:
                self._yanit(200, {"accessToken": "t"})
        elif yol.endswith("/sessions"):
            oturum = f"oturum-{len(SahteApi.istekler)}"
            self._yanit(201, {"sessionId": oturum, "state": "ConsentPending"})
        elif yol.endswith(("/frames", "/audio")):
            self._yanit(202)
        elif yol.endswith("/submit"):
            self._yanit(204)
        else:
            self._yanit(200, {"state": "InProgress"})


@pytest.fixture
def sahte_api():
    SahteApi.istekler = []
    SahteApi.reddedilen = None
    sunucu = ThreadingHTTPServer(("127.0.0.1", 0), SahteApi)
    is_parcacigi = threading.Thread(target=sunucu.serve_forever, daemon=True)
    is_parcacigi.start()
    yield f"http://127.0.0.1:{sunucu.server_address[1]}"
    sunucu.shutdown()


def _kos(api: str, tmp_path: Path) -> tuple[Path, float]:
    """3 adaylı, 3 sn ölçümlü koşu; çıktı klasörü ve geçen süre."""
    videolar = tmp_path / "videolar"
    videolar.mkdir()
    _sentetik_video(videolar / "P01.mp4", sure_sn=4)
    _sentetik_video(videolar / "P02.mp4", sure_sn=4)
    cikti = tmp_path / "cikti"

    komut = [
        sys.executable, "-m", "locust", "-f", str(BURASI / "locustfile.py"),
        "--headless", "-u", "3", "-r", "3", "--run-time", "60s", "--only-summary",
        "--host", api,
        "--sinav-id", "sinav1", "--kare-hizi", "2", "--videolar", str(videolar),
        "--olcum-sn", "3", "--hazirlik-sn", "20", "--cikti", str(cikti),
    ]  # fmt: skip
    ortam = {**os.environ, "DENEY3_SIFRE": "Gelistirme-Sifresi-123"}
    bas = time.monotonic()
    sonuc = subprocess.run(komut, cwd=BURASI, env=ortam, capture_output=True, text=True, timeout=120, check=False)
    assert (cikti / "olcum.json").exists(), sonuc.stderr[-2000:]
    return cikti, time.monotonic() - bas


def test_kurulumda_dusen_aday_kaydediliyor_digerleri_suruyor(
    sahte_api: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(SahteApi, "reddedilen", "deney02@aiguard.local")

    cikti, sure = _kos(sahte_api, tmp_path)

    olcum = json.loads((cikti / "olcum.json").read_text(encoding="utf-8"))
    assert (olcum["hazir"], olcum["basarisiz"]) == (2, 1)
    with open(cikti / "adaylar.csv", encoding="utf-8") as dosya:
        adaylar = {a["eposta"]: a for a in csv.DictReader(dosya)}
    assert "HTTP 401" in adaylar["deney02@aiguard.local"]["hata"]
    assert int(adaylar["deney01@aiguard.local"]["gonderilen_kare"]) == 6
    assert sure < 45  # süre sınırını (60 sn) beklemeden kapandı


def test_sanal_adaylar_sinava_girip_kare_ve_ses_gonderiyor(sahte_api: str, tmp_path: Path) -> None:
    cikti, _ = _kos(sahte_api, tmp_path)

    olcum = json.loads((cikti / "olcum.json").read_text(encoding="utf-8"))
    assert (olcum["aday"], olcum["hazir"], olcum["basarisiz"], olcum["kare_hizi"]) == (3, 3, 0, 2)
    assert olcum["olcum_bitis"] - olcum["olcum_baslangic"] == pytest.approx(3)

    with open(cikti / "adaylar.csv", encoding="utf-8") as dosya:
        adaylar = list(csv.DictReader(dosya))
    assert [a["eposta"] for a in adaylar] == [f"deney0{i}@aiguard.local" for i in (1, 2, 3)]
    assert [a["video"] for a in adaylar] == ["P01", "P02", "P01"]
    for aday in adaylar:
        # 3 sn × 2 kare/sn; sahte API hemen yanıtladığı için tik atlanmıyor.
        assert int(aday["tik"]) == 6 and int(aday["gonderilen_kare"]) == 6
        assert aday["hata"] == ""

    with open(cikti / "istekler.csv", encoding="utf-8") as dosya:
        istekler = list(csv.DictReader(dosya))
    kareler = [i for i in istekler if i["tur"] == "kare"]
    sesler = [i for i in istekler if i["tur"] == "ses"]
    assert len(kareler) == 18
    assert 6 <= len(sesler) <= 9  # aday başına ~3 parça
    assert all(i["durum"] == "202" for i in istekler)
    assert all(float(i["gonderim"]) >= olcum["olcum_baslangic"] for i in istekler)

    yollar = [yol for _, yol in SahteApi.istekler]
    for adim in ("/consent", "/agent/continue", "/verify", "/submit"):
        assert sum(y.endswith(adim) for y in yollar) == 3, adim
