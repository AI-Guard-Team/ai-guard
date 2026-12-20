"""kaynak.py testleri: sentetik bir videoyla (yüz yok, gönüllü kaydı kullanılmıyor)."""

from __future__ import annotations

import io
import wave
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest
from PIL import Image

import kaynak


def _sentetik_video(yol: Path, sure_sn: int = 3, kare_hizi: int = 10, genislik: int = 800, ses: bool = True) -> Path:
    with av.open(str(yol), "w") as kap:
        video = kap.add_stream("mpeg4", rate=kare_hizi)
        video.width, video.height, video.pix_fmt = genislik, 600, "yuv420p"
        ses_akisi = kap.add_stream("aac", rate=44_100, layout="mono") if ses else None
        for i in range(sure_sn * kare_hizi):
            dizi = np.full((600, genislik, 3), (i * 8) % 255, dtype=np.uint8)
            for paket in video.encode(av.VideoFrame.from_ndarray(dizi, format="rgb24")):
                kap.mux(paket)
        for paket in video.encode(None):
            kap.mux(paket)
        if ses_akisi is not None:
            t = np.arange(sure_sn * 44_100) / 44_100
            ornekler = (np.sin(2 * np.pi * 440 * t) * 8000).astype(np.float32)
            for bas in range(0, len(ornekler), 1024):
                kare = av.AudioFrame.from_ndarray(
                    ornekler[bas : bas + 1024].reshape(1, -1), format="flt", layout="mono"
                )
                kare.sample_rate = 44_100
                kare.pts = bas
                kare.time_base = Fraction(1, 44_100)
                for paket in ses_akisi.encode(kare):
                    kap.mux(paket)
            for paket in ses_akisi.encode(None):
                kap.mux(paket)
    return yol


@pytest.fixture
def video(tmp_path: Path) -> Path:
    return _sentetik_video(tmp_path / "P01.mp4")


@pytest.mark.parametrize("kare_hizi, beklenen", [(1, 3), (2, 6)])
def test_kareler_istenen_hizda_ve_tarayicidaki_bicimde(video: Path, kare_hizi: int, beklenen: int) -> None:
    kareler = kaynak.video_kareleri(video, kare_hizi)

    assert len(kareler) == beklenen
    for kare in kareler:
        assert kare[:3] == b"\xff\xd8\xff"  # JPEG
        assert Image.open(io.BytesIO(kare)).size == (640, 480)  # en fazla 640 px, oran korunuyor


def test_sure_siniri_uygulaniyor(video: Path) -> None:
    assert len(kaynak.video_kareleri(video, 2, sure_sn=1.0)) == 2


def test_webm_parcalari_tek_basina_cozulebiliyor(video: Path) -> None:
    parcalar = kaynak.ses_parcalari(video, "webm")

    assert len(parcalar) == 3
    for parca in parcalar:
        assert parca[:4] == b"\x1a\x45\xdf\xa3"  # EBML (WebM)
        with av.open(io.BytesIO(parca)) as kap:
            assert kap.streams.audio[0].codec_context.name == "opus"
            ornek = sum(k.samples for k in kap.decode(audio=0))
        assert 0.9 * 48_000 <= ornek <= 1.1 * 48_000
        assert len(parca) < 256 * 1024  # API sınırı


def test_wav_parcalari_16_khz_mono(video: Path) -> None:
    parcalar = kaynak.ses_parcalari(video, "wav")

    assert len(parcalar) == 3
    with wave.open(io.BytesIO(parcalar[0])) as wav:
        assert (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (1, 16_000, 2)
        assert wav.getnframes() == 16_000


def test_sesi_olmayan_video_bos_liste_veriyor(tmp_path: Path) -> None:
    video = _sentetik_video(tmp_path / "sessiz.mp4", ses=False)

    assert kaynak.ses_parcalari(video) == []
    assert len(kaynak.video_kareleri(video, 1)) == 3


def test_videolar_ada_gore_sirali(tmp_path: Path) -> None:
    for ad in ("P02.mp4", "P01.mkv", "notlar.txt"):
        (tmp_path / ad).write_bytes(b"")

    assert [p.name for p in kaynak.videolari_bul(tmp_path)] == ["P01.mkv", "P02.mp4"]
    bos = tmp_path / "bos"
    bos.mkdir()
    with pytest.raises(FileNotFoundError):
        kaynak.videolari_bul(bos)


def test_gecersiz_parametreler(video: Path) -> None:
    with pytest.raises(ValueError):
        kaynak.video_kareleri(video, 0)
    with pytest.raises(ValueError):
        kaynak.ses_parcalari(video, "mp3")
