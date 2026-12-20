"""deney.py, istemci.py ve hazirla.py testleri; API yerine istekleri kaydeden sahte oturum."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

import deney
import hazirla
from istemci import ApiHatasi, Istemci


class SahteYanit:
    def __init__(self, durum: int, veri: object = None) -> None:
        self.status_code = durum
        self._veri = veri
        self.text = json.dumps(veri) if veri is not None else ""

    def json(self) -> object:
        return self._veri


class SahteHttp:
    """`requests.Session.request` yerine: (yöntem, yol) → yanıt. İstekleri sırayla saklıyor."""

    def __init__(self, yanitlar: dict[tuple[str, str], SahteYanit] | None = None) -> None:
        self.yanitlar = yanitlar or {}
        self.istekler: list[tuple[str, str, dict]] = []

    def request(self, yontem: str, url: str, **kw):
        yol = url.split("://", 1)[-1].split("/", 1)[-1]
        self.istekler.append((yontem, "/" + yol, kw))
        return self.yanitlar.get((yontem, "/" + yol), SahteYanit(200, {}))


class SahteLocustHttp(SahteHttp):
    request_event = object()  # Locust HttpSession'da var; istemci "name" eklemeli


def test_aday_epostasi_api_tohumuyla_ayni() -> None:
    assert deney.aday_epostasi(1) == "deney01@aiguard.local"
    assert deney.aday_epostasi(50) == "deney50@aiguard.local"
    with pytest.raises(ValueError):
        deney.aday_epostasi(0)


def test_adaylar_videolari_sirayla_paylasiyor() -> None:
    assert [deney.video_indeksi(i, 10) for i in (1, 10, 11, 50)] == [0, 9, 0, 9]
    with pytest.raises(ValueError):
        deney.video_indeksi(1, 0)


def test_kosu_plani_her_kosulu_tekrar_kadar_iceriyor_ve_sabit() -> None:
    plan = deney.kosu_plani()

    assert len(plan) == 3 * 2 * 10
    assert Counter((k.aday, k.kare_hizi) for k in plan) == {(a, k): 10 for a in (10, 25, 50) for k in (1, 2)}
    assert plan == deney.kosu_plani()  # aynı tohum, aynı sıra
    assert [k.sira for k in plan] == list(range(1, 61))
    # Karışık: ilk altı koşu aynı koşulun tekrarları değil.
    assert len({(k.aday, k.kare_hizi) for k in plan[:6]}) > 1
    assert plan[0].ad.startswith("01_a")


def test_sifre_ortam_degiskeninden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DENEY3_SIFRE", raising=False)
    with pytest.raises(SystemExit):
        deney.sifre()
    monkeypatch.setenv("DENEY3_SIFRE", "Gelistirme-Sifresi-123")
    assert deney.sifre() == "Gelistirme-Sifresi-123"


def test_giristen_sonra_belirtec_gonderiliyor() -> None:
    http = SahteHttp({("POST", "/api/auth/login"): SahteYanit(200, {"accessToken": "abc"})})
    istemci = Istemci(http, "http://sunucu:8080/")

    istemci.giris("deney01@aiguard.local", "sifre")
    istemci.oturum("o1")

    assert http.istekler[0][2]["json"] == {"email": "deney01@aiguard.local", "password": "sifre"}
    assert http.istekler[1][2]["headers"]["Authorization"] == "Bearer abc"
    assert "name" not in http.istekler[1][2]  # düz requests "name" almıyor


def test_locust_oturumunda_istek_adi_veriliyor() -> None:
    http = SahteLocustHttp({("POST", "/api/sessions/o1/frames"): SahteYanit(202)})
    yanit = Istemci(http).kare_gonder("o1", b"\xff\xd8\xff")

    assert yanit.status_code == 202
    yontem, yol, kw = http.istekler[0]
    assert (yontem, yol, kw["name"]) == ("POST", "/api/sessions/o1/frames", "/frames")
    assert kw["files"]["frame"][2] == "image/jpeg"


def test_ses_bicimi_icerikten_seciliyor() -> None:
    http = SahteHttp()
    istemci = Istemci(http)
    istemci.ses_gonder("o1", b"RIFF....WAVE")
    istemci.ses_gonder("o1", b"\x1a\x45\xdf\xa3")

    assert http.istekler[0][2]["files"]["audio"][2] == "audio/wav"
    assert http.istekler[1][2]["files"]["audio"][2] == "audio/webm"


def test_beklenmeyen_durum_hata_veriyor() -> None:
    http = SahteHttp({("POST", "/api/sessions/o1/consent"): SahteYanit(409, {"title": "adımda değil"})})
    http.yanitlar[("GET", "/api/consent-texts/Session")] = SahteYanit(200, {"version": "1.0"})

    with pytest.raises(ApiHatasi) as hata:
        Istemci(http).oturum_rizasi("o1")
    assert hata.value.durum == 409
    assert http.istekler[-1][2]["json"] == {"accepted": True, "textVersion": "1.0"}


def test_ajansiz_devam_gerekceyle() -> None:
    http = SahteHttp()
    Istemci(http).ajansiz_devam("o1")

    govde = http.istekler[0][2]["json"]
    assert govde["mode"] == "noAgent" and "Deney 3" in govde["reason"]


def test_sinav_hazirligi_soru_ve_atamalar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DENEY3_SIFRE", "Gelistirme-Sifresi-123")
    adaylar = [{"id": f"id{i}", "email": deney.aday_epostasi(i)} for i in range(1, 4)]
    http = SahteHttp(
        {
            ("POST", "/api/auth/login"): SahteYanit(200, {"accessToken": "t"}),
            ("POST", "/api/exams"): SahteYanit(201, {"id": "sinav1"}),
            ("POST", "/api/exams/sinav1/questions"): SahteYanit(201, {"id": "s1"}),
            ("POST", "/api/exams/sinav1/assignments"): SahteYanit(201, {"id": "x"}),
            ("GET", "/api/users"): SahteYanit(200, adaylar),
        }
    )
    monkeypatch.setattr(hazirla.requests, "Session", lambda: http)

    assert hazirla.sinav_hazirla("http://sunucu", 2, "Deney 3 · deneme") == "sinav1"

    sinav = next(kw["json"] for y, p, kw in http.istekler if (y, p) == ("POST", "/api/exams"))
    assert sinav["durationMinutes"] == hazirla.SINAV_SURESI_DK and sinav["retentionDays"] == 1
    atananlar = [kw["json"]["userId"] for y, p, kw in http.istekler if p.endswith("/assignments")]
    assert atananlar == ["id1", "id2"]


def test_eksik_sanal_aday_aciklamayla_duruyor(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DENEY3_SIFRE", "Gelistirme-Sifresi-123")
    http = SahteHttp(
        {
            ("POST", "/api/auth/login"): SahteYanit(200, {"accessToken": "t"}),
            ("GET", "/api/users"): SahteYanit(200, []),
        }
    )
    monkeypatch.setattr(hazirla.requests, "Session", lambda: http)

    with pytest.raises(SystemExit, match="Seed:LoadTestCandidates"):
        hazirla.adaylari_hazirla("http://sunucu", [tmp_path / "P01.mp4"], 1)


def test_hazir_aday_atlanip_rizasizdan_riza_aliniyor(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DENEY3_SIFRE", "Gelistirme-Sifresi-123")
    adaylar = [
        {"id": "id1", "email": deney.aday_epostasi(1), "biometricConsent": True, "photoEnrolledAt": "2026-12-01"},
        {"id": "id2", "email": deney.aday_epostasi(2), "biometricConsent": False, "photoEnrolledAt": None},
    ]
    http = SahteHttp(
        {
            ("POST", "/api/auth/login"): SahteYanit(200, {"accessToken": "t"}),
            ("GET", "/api/users"): SahteYanit(200, adaylar),
            ("GET", "/api/consent-texts/Biometric"): SahteYanit(200, {"version": "2"}),
            ("POST", "/api/me/biometric-consent"): SahteYanit(204),
            # İlk karede yüz yok (422), ikincisi kabul.
        }
    )
    yuklemeler = iter([SahteYanit(422, {"title": "yüz yok"}), SahteYanit(204)])
    asil = http.request

    def request(yontem: str, url: str, **kw):
        if url.endswith("/api/users/id2/photo"):
            http.istekler.append((yontem, url, kw))
            return next(yuklemeler)
        return asil(yontem, url, **kw)

    http.request = request
    monkeypatch.setattr(hazirla.requests, "Session", lambda: http)
    monkeypatch.setattr(hazirla.kaynak, "video_kareleri", lambda yol, hiz, sure_sn: [b"k1", b"k2", b"k3"])

    hazirla.adaylari_hazirla("http://sunucu", [tmp_path / "P01.mp4"], 2)

    riza = [kw["json"] for y, p, kw in http.istekler if p == "/api/me/biometric-consent"]
    assert riza == [{"textVersion": "2"}]  # yalnızca rızası olmayan aday
    fotolar = [kw["files"]["photo"][1] for y, p, kw in http.istekler if p.endswith("/photo")]
    assert fotolar == [b"k1", b"k2"]  # aday 1 atlandı; aday 2'de ikinci kare kabul edildi
