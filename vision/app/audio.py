"""Base64 ses çözme (D5, docs/contracts.md 6. bölüm). Ses yalnızca bellekte tutulur, diske yazılmaz.

Kabul edilen biçimler WebM/Opus (tarayıcı, S-22) ve PCM WAV. Çözme ve yeniden örnekleme PyAV (av) ile, gömülü
FFmpeg üzerinden yapılır (MIMARI-KARARLAR K-51). Kurallar:
- İlk baytlar istekteki `format` ile tutmalı (WebM: EBML `1A 45 DF A3`, WAV: `RIFF….WAVE`; api'deki
  SessionMediaService.DetectAudio ile aynı imza).
- Demuxer biçime göre zorla seçilir, FFmpeg biçimi kendisi tahmin etmez; veri BytesIO'dan okunur, geçici dosya yok.
- Codec beyaz listesi: WebM'de yalnızca Opus, WAV'da yalnızca PCM.
- Çözme akış hâlinde yapılır ve süre MAX_AUDIO_SEC'i geçince kesilir: 256 KiB'lık düşük bit hızlı Opus
  dakikalarca ses taşıyabilir.
Çıktı 16 kHz mono float32 (−1…1). Kanallar eşit ağırlıkla ortalanır; FFmpeg'in mono'ya indirmesi kanalları −3 dB
ile topluyor (aynı sesli iki kanal 1,41 kat yükseliyor). Sınırı aşan ya da çözülemeyen her ses INVALID_AUDIO'dur.
"""

from __future__ import annotations

import base64
import binascii
import io

import av
import numpy as np

from app.errors import ServiceError
from app.images import base64_length
from app.models.speech_detector import SAMPLE_RATE

# api'deki SessionMediaService.MaxAudioBytes (S-22) ve base64 karşılığı.
MAX_AUDIO_BYTES = 256 * 1024
MAX_AUDIO_B64 = base64_length(MAX_AUDIO_BYTES)  # 349 528

# Çözülmüş ses en fazla bu kadar sürebilir. Tarayıcı ~1 sn gönderiyor; 256 KiB'lık 16 kHz mono 16 bit WAV ~8 sn.
MAX_AUDIO_SEC = 10.0

_EBML = b"\x1a\x45\xdf\xa3"
_DEMUXER = {"webm": "matroska", "wav": "wav"}


def invalid_audio(message: str = "Ses çözülemedi.") -> ServiceError:
    return ServiceError(422, "INVALID_AUDIO", message)


def has_signature(data: bytes, fmt: str) -> bool:
    if fmt == "webm":
        return data.startswith(_EBML)
    if fmt == "wav":
        return len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WAVE"
    return False


def _codec_allowed(fmt: str, codec: str) -> bool:
    return codec == "opus" if fmt == "webm" else codec.startswith("pcm_")


def _decode(data: bytes, fmt: str) -> np.ndarray:
    parts: list[np.ndarray] = []
    with av.open(io.BytesIO(data), mode="r", format=_DEMUXER[fmt]) as container:
        if not container.streams.audio:
            raise invalid_audio("Dosyada ses akışı yok.")
        stream = container.streams.audio[0]
        if not _codec_allowed(fmt, stream.codec_context.name):
            raise invalid_audio(f"Desteklenmeyen ses kodlaması: {stream.codec_context.name}.")
        # Düzlemsel float, kanal düzeni korunur; mono'ya indirme aşağıda eşit ağırlıkla.
        resampler = av.AudioResampler(format="fltp", rate=SAMPLE_RATE)
        seconds = 0.0
        for frame in container.decode(stream):
            seconds += frame.samples / frame.sample_rate
            if seconds > MAX_AUDIO_SEC:
                raise invalid_audio(f"Ses parçası en fazla {MAX_AUDIO_SEC:g} saniye olabilir.")
            parts.extend(out.to_ndarray().mean(axis=0) for out in resampler.resample(frame))
        parts.extend(out.to_ndarray().mean(axis=0) for out in resampler.resample(None))
    return np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)


def decode_bytes(data: bytes, fmt: str) -> np.ndarray:
    """WebM/Opus ya da PCM WAV baytları → 16 kHz mono float32."""
    if fmt not in _DEMUXER:
        raise invalid_audio("Ses biçimi webm ya da wav olmalı.")
    if not has_signature(data, fmt):
        raise invalid_audio(f"Ses {fmt} değil ya da başlığı okunamadı.")
    try:
        audio = _decode(data, fmt)
    except ServiceError:
        raise
    except (av.FFmpegError, ValueError, OSError, EOFError, IndexError):
        raise invalid_audio() from None
    if audio.size == 0:
        raise invalid_audio("Seste örnek yok.")
    if not np.all(np.isfinite(audio)):
        raise invalid_audio("Ses sonlu olmayan örnek içeriyor.")
    return np.clip(audio, -1.0, 1.0)


def decode_base64(value: str, fmt: str) -> np.ndarray:
    try:
        data = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise invalid_audio("Base64 çözülemedi.") from None
    return decode_bytes(data, fmt)
