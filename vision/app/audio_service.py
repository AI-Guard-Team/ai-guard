"""Sınav sırası ses analizi (D5, docs/contracts.md 6. bölüm): parça başına konuşma ölçümü, olay kararı yok.

Servis durumsuzdur: Silero'nun durumu her istekte sıfırlanır, `SPEECH` olayının kuralları api'de (S-20, K-16).
Konuşmacı tanıma ve metne dökme yok. Ses, olasılık ve skor günlüğe yazılmaz (K-27).

Karar (K-51). Silero her 32 ms'lik pencere için bir olasılık verir (p_i). k = ceil(min_speech_sec / 0,032)
pencere (0,25 sn → 8); parça k pencereden kısaysa k = pencere sayısı.
- prob = art arda k penceredeki en düşük olasılıkların en büyüğü: en az min_speech_sec boyunca kesintisiz korunan en
  yüksek olasılık. Tek bir gürültü penceresi prob'u yükseltemez.
- speech = prob ≥ vad_threshold (sözleşmedeki cümle). Bu, "en az k ardışık pencere eşiği geçiyor" ile aynı şey.
- speechSec = eşiği geçen ve en az k pencere süren koşuların toplam süresi; speech=false ise 0.
- durationSec = 16 kHz'e dönüştürülmüş örnek sayısı / 16000 (son pencerenin dolgusu sayılmaz).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import numpy as np

from app.audio import decode_base64
from app.models import Models
from app.models.speech_detector import WINDOW_SEC


@dataclass(frozen=True)
class AudioThresholds:
    vad_threshold: float
    min_speech_sec: float

    @classmethod
    def from_config(cls, config: dict) -> AudioThresholds:
        audio = config.get("audio") or {}
        values = {"vad_threshold": audio.get("vad_threshold"), "min_speech_sec": audio.get("min_speech_sec")}
        empty = [k for k, v in values.items() if v is None]
        if empty:
            raise ValueError(f"config.yaml'da eşik tanımlı değil: {', '.join(empty)}")
        th = cls(**{k: float(v) for k, v in values.items()})
        if not 0 < th.vad_threshold < 1:
            raise ValueError(f"audio.vad_threshold 0 ile 1 arasında olmalı, gelen {th.vad_threshold}")
        if th.min_speech_sec < 0:
            raise ValueError(f"audio.min_speech_sec negatif olamaz, gelen {th.min_speech_sec}")
        return th

    @property
    def min_windows(self) -> int:
        # Küçük pay: 0,256 / 0,032 kayan noktada 8,000…01 çıkıp 9'a yuvarlanmasın.
        return max(1, math.ceil(self.min_speech_sec / WINDOW_SEC - 1e-9))


@dataclass(frozen=True)
class SpeechDecision:
    speech: bool
    prob: float
    speech_sec: float


@dataclass(frozen=True)
class AudioResult:
    speech: bool
    prob: float
    speech_sec: float
    duration_sec: float
    processing_ms: int


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """True koşularının [başlangıç, bitiş) aralıkları."""
    padded = np.concatenate([[False], mask, [False]]).astype(np.int8)
    edges = np.flatnonzero(np.diff(padded))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def decide(probabilities: np.ndarray, duration_sec: float, th: AudioThresholds) -> SpeechDecision:
    # float64: eşik ile float32 olasılık sınırda iki farklı hassasiyette karşılaştırılmasın.
    probs = np.clip(np.asarray(probabilities, dtype=np.float64), 0.0, 1.0)
    if probs.size == 0:
        return SpeechDecision(False, 0.0, 0.0)
    k = min(th.min_windows, probs.size)
    prob = float(np.lib.stride_tricks.sliding_window_view(probs, k).min(axis=1).max())
    speech = prob >= th.vad_threshold

    speech_sec = 0.0
    for start, end in _runs(probs >= th.vad_threshold):
        if end - start >= k:
            speech_sec += min(end * WINDOW_SEC, duration_sec) - start * WINDOW_SEC
    return SpeechDecision(speech, prob, max(0.0, min(speech_sec, duration_sec)))


def analyze(models: Models, chunk_b64: str, fmt: str, th: AudioThresholds) -> AudioResult:
    """Tek ses parçasının ölçümü. Ses çözülemezse 422 INVALID_AUDIO (model çalışmaz)."""
    start = time.perf_counter()
    audio = decode_base64(chunk_b64, fmt)
    result = models.speech.predict(audio)
    del audio  # ses bu noktadan sonra tutulmuyor; dönen sonuçta yalnızca sayılar var
    decision = decide(result.probabilities, result.duration_sec, th)
    processing_ms = round((time.perf_counter() - start) * 1000)
    return AudioResult(decision.speech, decision.prob, decision.speech_sec, result.duration_sec, processing_ms)
