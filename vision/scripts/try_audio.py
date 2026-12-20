"""Elle deneme aracı (D5): bir WAV ya da WebM dosyasında konuşma tespiti.

    cd vision
    .venv\\Scripts\\python scripts/try_audio.py C:\\yol\\kayit.wav
    .venv\\Scripts\\python scripts/try_audio.py C:\\yol\\kayit.webm --whole
    .venv\\Scripts\\python scripts/try_audio.py C:\\yol\\kayit.wav --as webm

Servisle aynı kod çalışır (app.audio_service, config.yaml'daki vad_threshold ve min_speech_sec); uvicorn ve servis
anahtarı gerekmez. Biçim dosyanın ilk baytlarından anlaşılır (api'deki kural).

Varsayılan: dosya 16 kHz mono'ya çözülüp tarayıcı gibi 1 sn'lik parçalara bölünür, her parça yeniden kodlanıp
(--as wav: 16 kHz mono 16 bit WAV, --as webm: tarayıcıdaki gibi 48 kHz Opus 32 kbps) ayrı ayrı analiz edilir.
--whole: dosya olduğu gibi tek parça gönderilir (sözleşme sınırları geçerli: en fazla 256 KiB ve 10 sn).

Olaylar yalnızca bilgi için gösterilir; SPEECH olayının kuralı api'de (S-20). Ses diske yazılmaz: parçalar bellekte
kodlanır. Mikrofondan kayıt yok.
"""

from __future__ import annotations

import argparse
import base64
import io
import sys
import wave
from pathlib import Path

import av
import numpy as np

VISION_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(VISION_DIR))

from app import audio_service
from app.audio import MAX_AUDIO_BYTES, decode_bytes, has_signature
from app.config import get_settings
from app.errors import ServiceError
from app.models.speech_detector import SAMPLE_RATE, SpeechDetector

CHUNK_SEC = 1.0  # S4 mediaMonitor: ~1 sn'lik parçalar
WEBM_BITRATE = 32000  # S4 mediaCapture: audioBitsPerSecond


def detect_format(data: bytes) -> str | None:
    return next((fmt for fmt in ("webm", "wav") if has_signature(data, fmt)), None)


def wav_chunk(samples: np.ndarray) -> bytes:
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)
    return buf.getvalue()


def webm_chunk(samples: np.ndarray) -> bytes:
    frame = av.AudioFrame.from_ndarray(samples.astype(np.float32)[None], format="fltp", layout="mono")
    frame.sample_rate = SAMPLE_RATE
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=48000)
    buf = io.BytesIO()
    with av.open(buf, "w", format="webm") as out:
        stream = out.add_stream("libopus", rate=48000, layout="mono")
        stream.bit_rate = WEBM_BITRATE
        for resampled in [*resampler.resample(frame), *resampler.resample(None)]:
            for packet in stream.encode(resampled):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def decode_whole_file(data: bytes, fmt: str) -> np.ndarray:
    """Uzun dosyalar için: servisteki 10 sn sınırı olmadan 16 kHz mono'ya çözme (yalnızca bu araçta)."""
    import app.audio as audio_module

    original = audio_module.MAX_AUDIO_SEC
    audio_module.MAX_AUDIO_SEC = float("inf")
    try:
        return decode_bytes(data, fmt)
    finally:
        audio_module.MAX_AUDIO_SEC = original


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path, help="WAV ya da WebM dosyası")
    parser.add_argument("--as", dest="as_format", choices=["wav", "webm"], default="wav",
                        help="parçaların gönderileceği biçim (varsayılan: wav)")
    parser.add_argument("--whole", action="store_true", help="dosyayı bölmeden tek parça gönder")
    args = parser.parse_args()

    data = args.file.read_bytes()
    fmt = detect_format(data)
    if fmt is None:
        print("Dosya WAV ya da WebM değil (ilk baytlar tanınmadı).")
        return 1

    settings = get_settings()
    th = audio_service.AudioThresholds.from_config(settings.thresholds)
    models = type("Models", (), {"speech": SpeechDetector(settings.model_dir)})()
    print(f"{args.file.name}: {fmt}, {len(data) / 1024:.1f} KiB; vad_threshold {th.vad_threshold}, "
          f"min_speech_sec {th.min_speech_sec}")

    if args.whole:
        if len(data) > MAX_AUDIO_BYTES:
            print(f"VALIDATION_ERROR: dosya {MAX_AUDIO_BYTES // 1024} KiB'tan büyük, uç bu isteği reddeder.")
            return 1
        chunks = [(0.0, data, fmt)]
    else:
        try:
            audio = decode_whole_file(data, fmt)
        except ServiceError as e:
            print(f"{e.code}: {e.message}")
            return 1
        step = round(CHUNK_SEC * SAMPLE_RATE)
        encoder = webm_chunk if args.as_format == "webm" else wav_chunk
        chunks = [(i / SAMPLE_RATE, encoder(audio[i:i + step]), args.as_format) for i in range(0, len(audio), step)]
        print(f"{len(audio) / SAMPLE_RATE:.1f} sn, {len(chunks)} parça, {args.as_format} olarak gönderiliyor")

    speech_count, times = 0, []
    for start, chunk, chunk_fmt in chunks:
        b64 = base64.b64encode(chunk).decode()
        try:
            r = audio_service.analyze(models, b64, chunk_fmt, th)
        except ServiceError as e:
            print(f"{start:7.1f} sn  {e.code}: {e.message}")
            continue
        speech_count += r.speech
        times.append(r.processing_ms)
        mark = "KONUŞMA" if r.speech else "-"
        print(f"{start:7.1f} sn  {mark:8s} prob={r.prob:.3f}  speechSec={r.speech_sec:.2f}  "
              f"durationSec={r.duration_sec:.2f}  {r.processing_ms} ms")

    if times:
        print(f"Özet: {speech_count}/{len(times)} parçada konuşma; ortalama işlem süresi "
              f"{sum(times) / len(times):.1f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
