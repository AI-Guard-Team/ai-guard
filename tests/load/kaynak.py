"""Kayıtlı kamera videosundan sınav ekranının göndereceği kareleri ve ses parçalarını üretir (A6, Deney 3).

Tarayıcıdaki gönderimle aynı biçim (web/src/features/exam/mediaCapture.ts, mediaMonitor.ts):
- kare: en fazla 640 px genişlik, JPEG kalite 0.8;
- ses: ~1 sn'lik parça, her parça tek başına çözülebilen ayrı dosya (WebM/Opus; istenirse WAV).

Kareler ve sesler yalnızca bellekte tutuluyor, diske yazılmıyor: gönüllü kayıtlarından türetilmiş görüntü
şifreli diskteki videonun dışına çıkmasın (D3 kartı, KVKK).
"""

from __future__ import annotations

import io
import math
import wave
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

MAKS_GENISLIK = 640
JPEG_KALITESI = 80
PARCA_SN = 1.0
VIDEO_UZANTILARI = {".mp4", ".mkv", ".webm", ".avi", ".mov"}

# WebM/Opus: tarayıcının MediaRecorder'ı gibi 48 kHz mono. Opus 20 ms'lik çerçeve istiyor.
OPUS_HIZI = 48_000
OPUS_CERCEVE = 960
# Tarayıcının gönderdiği bit hızı (docs/contracts.md 6. bölüm: 48 kHz, 32 kbps).
OPUS_BIT_HIZI = 32_000
# WAV: görüntü servisinin zaten dönüştürdüğü biçim (16 kHz mono, 16 bit).
WAV_HIZI = 16_000


@dataclass(frozen=True)
class VideoKaynagi:
    """Bir videonun kareleri (kare hızına göre) ve ses parçaları."""

    ad: str
    kare_hizi: int
    kareler: list[bytes]
    sesler: list[bytes]


def videolari_bul(klasor: Path) -> list[Path]:
    """Klasördeki videolar, ada göre sıralı (P01, P02...). Sanal aday i, (i-1) % len(videolar) numaralı videoyu kullanır."""
    videolar = sorted(p for p in klasor.iterdir() if p.suffix.lower() in VIDEO_UZANTILARI)
    if not videolar:
        raise FileNotFoundError(f"{klasor} içinde video yok ({', '.join(sorted(VIDEO_UZANTILARI))}).")
    return videolar


def _jpeg(goruntu) -> bytes:
    if goruntu.width > MAKS_GENISLIK:
        oran = MAKS_GENISLIK / goruntu.width
        goruntu = goruntu.resize((MAKS_GENISLIK, round(goruntu.height * oran)))
    tampon = io.BytesIO()
    goruntu.convert("RGB").save(tampon, format="JPEG", quality=JPEG_KALITESI)
    return tampon.getvalue()


def video_kareleri(yol: Path, kare_hizi: int, sure_sn: float | None = None) -> list[bytes]:
    """`kare_hizi` (saniyede kare) aralıklarla alınmış JPEG kareler; t = 0, 1/kare_hizi, ... anlarındaki ilk kare."""
    if kare_hizi <= 0:
        raise ValueError("kare_hizi pozitif olmalı")
    aralik = 1.0 / kare_hizi
    kareler: list[bytes] = []
    sonraki = 0.0
    with av.open(str(yol)) as kap:
        akis = kap.streams.video[0]
        for kare in kap.decode(akis):
            if kare.time is None:
                continue
            if sure_sn is not None and kare.time >= sure_sn:
                break
            # Kayıttaki kare hızı ne olursa olsun, istenen anı geçen ilk kare alınıyor.
            if kare.time + 1e-6 >= sonraki:
                kareler.append(_jpeg(kare.to_image()))
                sonraki += aralik
                # Uzun boşluklu videoda (kayıt takıldıysa) atlanan anlar için aynı kare tekrarlanmıyor.
                while kare.time + 1e-6 >= sonraki:
                    sonraki += aralik
    return kareler


def _ses_ornekleri(yol: Path, hiz: int, sure_sn: float | None) -> np.ndarray:
    """Videonun sesi, mono 16 bit `hiz` Hz. Ses akışı yoksa boş dizi."""
    with av.open(str(yol)) as kap:
        if not kap.streams.audio:
            return np.zeros(0, dtype=np.int16)
        donusturucu = av.AudioResampler(format="s16", layout="mono", rate=hiz)
        parcalar: list[np.ndarray] = []
        for kare in kap.decode(kap.streams.audio[0]):
            for cikti in donusturucu.resample(kare):
                parcalar.append(cikti.to_ndarray().reshape(-1))
        for cikti in donusturucu.resample(None):
            parcalar.append(cikti.to_ndarray().reshape(-1))
    ornekler = np.concatenate(parcalar) if parcalar else np.zeros(0, dtype=np.int16)
    if sure_sn is not None:
        ornekler = ornekler[: int(sure_sn * hiz)]
    return ornekler.astype(np.int16, copy=False)


def wav_parcasi(ornekler: np.ndarray, hiz: int = WAV_HIZI) -> bytes:
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(hiz)
        wav.writeframes(ornekler.astype("<i2").tobytes())
    return tampon.getvalue()


def webm_parcasi(ornekler: np.ndarray, hiz: int = OPUS_HIZI) -> bytes:
    """Tek başına çözülebilen WebM/Opus dosyası; MediaRecorder'ın her parça için yeniden başlatılmasıyla aynı (S4)."""
    tampon = io.BytesIO()
    with av.open(tampon, "w", format="webm") as kap:
        akis = kap.add_stream("libopus", rate=hiz, layout="mono")
        akis.bit_rate = OPUS_BIT_HIZI
        eksik = (-len(ornekler)) % OPUS_CERCEVE
        dolu = np.concatenate([ornekler, np.zeros(eksik, dtype=np.int16)]) if eksik else ornekler
        for bas in range(0, len(dolu), OPUS_CERCEVE):
            kare = av.AudioFrame.from_ndarray(
                dolu[bas : bas + OPUS_CERCEVE].reshape(1, -1), format="s16", layout="mono"
            )
            kare.sample_rate = hiz
            kare.pts = bas
            kare.time_base = Fraction(1, hiz)
            for paket in akis.encode(kare):
                kap.mux(paket)
        for paket in akis.encode(None):
            kap.mux(paket)
    return tampon.getvalue()


def ses_parcalari(yol: Path, bicim: str = "webm", sure_sn: float | None = None) -> list[bytes]:
    """1 sn'lik ses parçaları. Son parça yarım saniyeden kısaysa atılıyor (tarayıcı da kısa kalan son kaydı göndermiyor)."""
    if bicim not in ("webm", "wav"):
        raise ValueError("bicim 'webm' ya da 'wav' olmalı")
    hiz = OPUS_HIZI if bicim == "webm" else WAV_HIZI
    ornekler = _ses_ornekleri(yol, hiz, sure_sn)
    boy = int(PARCA_SN * hiz)
    parca_sayisi = math.floor(len(ornekler) / boy + 0.5) if len(ornekler) else 0
    kodla = webm_parcasi if bicim == "webm" else wav_parcasi
    parcalar = []
    for i in range(parca_sayisi):
        parca = ornekler[i * boy : (i + 1) * boy]
        if len(parca) < boy // 2:
            break
        parcalar.append(kodla(parca, hiz))
    return parcalar


def videoyu_yukle(yol: Path, kare_hizi: int, sure_sn: float | None = None, ses_bicimi: str = "webm") -> VideoKaynagi:
    return VideoKaynagi(
        ad=yol.stem,
        kare_hizi=kare_hizi,
        kareler=video_kareleri(yol, kare_hizi, sure_sn),
        sesler=ses_parcalari(yol, ses_bicimi, sure_sn),
    )
