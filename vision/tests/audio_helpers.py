"""D5 testleri için bellekte ses üretimi. Repoya ses dosyası girmez (CONTRIBUTING.md); her şey burada üretilir ya da
`scripts/download_models.py --test-audio` ile indirilen Silero test kaydından kesilir.

- wav_bytes: standart kütüphanedeki `wave` ile PCM WAV (8/16/24/32 bit tam sayı); float_wav_bytes: IEEE float WAV.
- webm_bytes: PyAV ile WebM/Opus, 48 kHz, 32 kbps (tarayıcıdaki MediaRecorder ayarı, web/src/features/exam).
- Gürültüler: sabit tohumlu, genlik dBFS (RMS) cinsinden.
"""

from __future__ import annotations

import base64
import io
import os
import struct
import tempfile
import wave
from pathlib import Path

import av
import numpy as np

VISION_DIR = Path(__file__).resolve().parent.parent
TEST_WAV = VISION_DIR / "tests" / "_data" / "silero_test.wav"

# ---------- kodlama ----------


def _channels_first(samples: np.ndarray) -> np.ndarray:
    a = np.asarray(samples, dtype=np.float64)
    return a[None, :] if a.ndim == 1 else a


def wav_bytes(samples: np.ndarray, rate: int = 16000, sampwidth: int = 2) -> bytes:
    """(n,) ya da (kanal, n), −1…1 → PCM WAV. sampwidth 1 (u8), 2, 3, 4 (işaretli)."""
    a = np.clip(_channels_first(samples), -1.0, 1.0)
    interleaved = a.T.reshape(-1)
    if sampwidth == 1:
        data = np.round(interleaved * 127 + 128).astype(np.uint8).tobytes()
    else:
        peak = 2 ** (8 * sampwidth - 1) - 1
        ints = np.round(interleaved * peak).astype(np.int64)
        data = b"".join(int(v).to_bytes(sampwidth, "little", signed=True) for v in ints) if sampwidth == 3 \
            else ints.astype(f"<i{sampwidth}").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(a.shape[0])
        w.setsampwidth(sampwidth)
        w.setframerate(rate)
        w.writeframes(data)
    return buf.getvalue()


def float_wav_bytes(samples: np.ndarray, rate: int = 16000) -> bytes:
    """IEEE float (WAVE_FORMAT_IEEE_FLOAT = 3) WAV; `wave` modülü bunu yazamıyor."""
    a = _channels_first(samples).astype("<f4")
    data = a.T.reshape(-1).tobytes()
    channels = a.shape[0]
    fmt = struct.pack("<HHIIHH", 3, channels, rate, rate * channels * 4, channels * 4, 32)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def webm_bytes(samples: np.ndarray, rate: int = 16000, bitrate: int = 32000) -> bytes:
    """(n,) ya da (kanal, n) → WebM/Opus (48 kHz), tarayıcının her parçası gibi kendi başına tam bir dosya."""
    a = _channels_first(samples).astype(np.float32)
    layout = "mono" if a.shape[0] == 1 else "stereo"
    frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(a), format="fltp", layout=layout)
    frame.sample_rate = rate
    resampler = av.AudioResampler(format="fltp", layout=layout, rate=48000)
    buf = io.BytesIO()
    with av.open(buf, "w", format="webm") as out:
        stream = out.add_stream("libopus", rate=48000, layout=layout)
        stream.bit_rate = bitrate
        for resampled in [*resampler.resample(frame), *resampler.resample(None)]:
            for packet in stream.encode(resampled):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def encode(samples: np.ndarray, fmt: str, rate: int = 16000) -> bytes:
    return wav_bytes(samples, rate) if fmt == "wav" else webm_bytes(samples, rate)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


# ---------- sinyaller ----------

def db(level_dbfs: float) -> float:
    return 10 ** (level_dbfs / 20)


def _scale(x: np.ndarray, level_dbfs: float) -> np.ndarray:
    rms = float(np.sqrt(np.mean(x ** 2)))
    return (x / rms * db(level_dbfs)).astype(np.float32) if rms > 0 else x.astype(np.float32)


def sine(freq: float, seconds: float = 1.0, rate: int = 16000, amp: float = 0.3) -> np.ndarray:
    t = np.arange(round(seconds * rate)) / rate
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def silence(seconds: float = 1.0, rate: int = 16000) -> np.ndarray:
    return np.zeros(round(seconds * rate), np.float32)


def white_noise(level_dbfs: float, seconds: float = 1.0, rate: int = 16000, seed: int = 0) -> np.ndarray:
    return _scale(np.random.default_rng(seed).standard_normal(round(seconds * rate)), level_dbfs)


def _colored(exponent: float, level_dbfs: float, seconds: float, rate: int, seed: int) -> np.ndarray:
    n = round(seconds * rate)
    spectrum = np.fft.rfft(np.random.default_rng(seed).standard_normal(n))
    freqs = np.fft.rfftfreq(n, 1 / rate)
    freqs[0] = freqs[1]
    return _scale(np.fft.irfft(spectrum / freqs ** (exponent / 2), n), level_dbfs)


def pink_noise(level_dbfs: float, seconds: float = 1.0, rate: int = 16000, seed: int = 0) -> np.ndarray:
    """1/f gürültü (oda ve havalandırma sesi)."""
    return _colored(1.0, level_dbfs, seconds, rate, seed)


def brown_noise(level_dbfs: float, seconds: float = 1.0, rate: int = 16000, seed: int = 0) -> np.ndarray:
    """1/f² gürültü (fan uğultusu benzeri, düşük frekans ağırlıklı)."""
    return _colored(2.0, level_dbfs, seconds, rate, seed)


def mains_hum(level_dbfs: float, seconds: float = 1.0, rate: int = 16000) -> np.ndarray:
    """50 Hz şebeke uğultusu ve tek harmonikleri (150, 250, 350 Hz)."""
    t = np.arange(round(seconds * rate)) / rate
    x = sum(np.sin(2 * np.pi * f * t) / (i + 1) for i, f in enumerate((50, 150, 250, 350)))
    return _scale(x, level_dbfs)


def clicks(times_sec: list[float], seconds: float = 1.0, rate: int = 16000, amp: float = 0.8,
           floor_dbfs: float = -60, seed: int = 0) -> np.ndarray:
    """Hafif gürültü zemininde kısa (~5 ms) sönümlü darbeler: masaya vurma, klavye tuşu."""
    rng = np.random.default_rng(seed)
    x = white_noise(floor_dbfs, seconds, rate, seed).astype(np.float64)
    burst = rng.standard_normal(round(0.005 * rate)) * np.exp(-np.linspace(0, 6, round(0.005 * rate)))
    for t in times_sec:
        i = round(t * rate)
        x[i:i + burst.size] += amp * burst[: max(0, x.size - i)]
    return np.clip(x, -1, 1).astype(np.float32)


def typing(seconds: float = 1.0, rate: int = 16000, keys_per_sec: float = 8, seed: int = 1) -> np.ndarray:
    """Klavye tıkırtısı: saniyede ~8 tuş, düzensiz aralıklarla."""
    rng = np.random.default_rng(seed)
    n = int(seconds * keys_per_sec)
    times = np.sort(rng.uniform(0.02, seconds - 0.02, n)).tolist()
    return clicks(times, seconds, rate, amp=0.5, seed=seed)


# ---------- diske yazma yasağı ----------

def forbid_disk_writes(monkeypatch, tmp_dir: Path) -> None:
    """Geçici dosya ve yazma kipinde açma hata fırlatsın; TMP/TEMP boş bir klasöre yönlendirilsin.

    FFmpeg (C) geçici klasör kullansaydı Python yamaları onu yakalamazdı; test sonunda `tmp_dir` boş kalmalı.
    """
    def forbidden(*_args, **_kwargs):
        raise AssertionError("ses analizi sırasında geçici dosya açılmamalı")

    for name in ("mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile",
                 "TemporaryDirectory"):
        monkeypatch.setattr(tempfile, name, forbidden)

    real_open, real_os_open = open, os.open

    def guarded_open(file, mode="r", *args, **kwargs):
        if any(c in mode for c in "wax+"):
            raise AssertionError(f"yazma kipinde dosya açıldı: {file}")
        return real_open(file, mode, *args, **kwargs)

    def guarded_os_open(path, flags, *args, **kwargs):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            raise AssertionError(f"yazma kipinde dosya açıldı: {path}")
        return real_os_open(path, flags, *args, **kwargs)

    monkeypatch.setattr("builtins.open", guarded_open)
    monkeypatch.setattr(os, "open", guarded_os_open)
    for var in ("TMP", "TEMP", "TMPDIR"):
        monkeypatch.setenv(var, str(tmp_dir))


# ---------- Silero test kaydı ----------

def read_test_wav() -> np.ndarray:
    """60 sn, 16 kHz mono; −1…1 float32."""
    with wave.open(str(TEST_WAV), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
