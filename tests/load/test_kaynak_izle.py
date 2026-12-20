from __future__ import annotations

import json

import pytest

import kaynak_izle


@pytest.mark.parametrize(
    "deger, beklenen",
    [("512MiB / 15.5GiB", 512.0), ("1.5GiB / 15.5GiB", 1536.0), ("800KiB / 1GiB", 0.78125), ("0B / 0B", 0.0)],
)
def test_bellek_mb(deger: str, beklenen: float) -> None:
    assert kaynak_izle.bellek_mb(deger) == pytest.approx(beklenen)


def test_bellek_anlasilamazsa_hata() -> None:
    with pytest.raises(ValueError):
        kaynak_izle.bellek_mb("--")


@pytest.mark.parametrize(
    "ad, beklenen",
    [
        ("ai-guard-api-1", "api"),
        ("ai-guard-vision-1", "vision"),
        ("ai-guard_postgres_1", "postgres"),
        ("ai-guard-web-1", "web"),
        ("baska", "baska"),
    ],
)
def test_bilesen(ad: str, beklenen: str) -> None:
    assert kaynak_izle.bilesen(ad) == beklenen


def test_docker_satiri() -> None:
    satir = json.dumps({"Name": "ai-guard-api-1", "CPUPerc": "143.25%", "MemUsage": "412.6MiB / 15.5GiB"})
    assert kaynak_izle.docker_satiri(satir) == ("api", 143.25, pytest.approx(412.6))


@pytest.mark.parametrize(
    "ad, komut, beklenen",
    [
        ("AIGuard.Api.exe", [], "api"),
        ("dotnet.exe", ["dotnet", "run", "--project", "src/AIGuard.Api"], "api"),
        ("python.exe", ["python", "-m", "uvicorn", "app.main:app", "--port", "8000"], "vision"),
        ("postgres.exe", ["postgres"], "postgres"),
        ("python.exe", ["python", "locustfile.py"], None),
    ],
)
def test_surec_bileseni(ad: str, komut: list[str], beklenen: str | None) -> None:
    assert kaynak_izle.surec_bileseni(ad, komut) == beklenen


def test_psutil_olcumu_sistem_satiri_iceriyor() -> None:
    olcer = kaynak_izle.PsutilOlcer()
    satirlar = olcer.olc()
    sistem = [s for s in satirlar if s[0] == "sistem"]
    assert len(sistem) == 1 and sistem[0][2] > 0
