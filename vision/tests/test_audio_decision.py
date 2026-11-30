"""D5: konuşma kararı (app/audio_service.py decide) ve config.yaml'daki eşikler; model ve ses çözme yok.

Silero 32 ms'lik pencere başına olasılık verir. prob = art arda k penceredeki en düşük olasılıkların en büyüğü,
speech = prob ≥ vad_threshold, k = ⌈min_speech_sec / 0,032⌉ (K-51).
"""

import numpy as np
import pytest

from app.audio_service import AudioThresholds, SpeechDecision, decide
from app.config import get_settings
from app.models.speech_detector import WINDOW_SEC

TH = AudioThresholds(vad_threshold=0.5, min_speech_sec=0.25)  # k = 8 pencere


def probs_with_run(run: int, n: int = 32, at: int = 10, high: float = 0.9, low: float = 0.1) -> np.ndarray:
    p = np.full(n, low)
    p[at:at + run] = high
    return p


def test_min_windows_from_min_speech_sec():
    assert TH.min_windows == 8  # 0,25 / 0,032 = 7,8 → 8
    assert AudioThresholds(0.5, 0.256).min_windows == 8  # tam 8 pencere, kayan nokta 9'a yuvarlamasın
    assert AudioThresholds(0.5, 0.0).min_windows == 1


def test_single_noisy_window_is_not_speech():
    d = decide(probs_with_run(1, high=1.0), 1.0, TH)
    assert d.speech is False and d.prob == pytest.approx(0.1) and d.speech_sec == 0.0


@pytest.mark.parametrize(("run", "speech"), [(1, False), (5, False), (7, False), (8, True), (20, True)])
def test_consecutive_windows_needed(run, speech):
    d = decide(probs_with_run(run), 1.0, TH)
    assert d.speech is speech
    assert d.speech_sec == pytest.approx(run * WINDOW_SEC if speech else 0.0)


def test_scattered_high_windows_are_not_speech():
    p = np.full(32, 0.1)
    p[::2] = 0.95  # 16 pencere eşiğin üstünde, ama hiçbiri ardışık değil
    d = decide(p, 1.0, TH)
    assert d.speech is False and d.speech_sec == 0.0


def test_prob_is_level_sustained_for_min_speech():
    p = np.full(32, 0.1)
    p[4:14] = [0.6, 0.7, 0.8, 0.9, 0.95, 0.9, 0.8, 0.7, 0.65, 0.2]
    # 8 pencerelik dilimlerin en küçüklerinin en büyüğü: [0.6 … 0.65] → 0,6; [0.7 … 0.65] → 0,65
    d = decide(p, 1.0, TH)
    assert d.prob == pytest.approx(0.65)
    assert d.speech is True and d.speech_sec == pytest.approx(9 * WINDOW_SEC)


@pytest.mark.parametrize(("level", "speech"), [(0.5, True), (np.float32(0.49999997), False)])
def test_threshold_boundary_counts_as_speech(level, speech):
    d = decide(np.full(32, level, np.float32), 1.0, TH)
    assert d.speech is speech and (d.prob >= TH.vad_threshold) is speech


def test_speech_equals_prob_ge_threshold_on_random_inputs():
    # Sözleşmedeki cümle (speech = prob ≥ vad_threshold) ile ardışık pencere kuralı her girdide aynı sonucu vermeli.
    rng = np.random.default_rng(0)
    for _ in range(500):
        p = rng.uniform(0, 1, rng.integers(1, 80)) ** rng.uniform(0.3, 3)
        d = decide(p, len(p) * WINDOW_SEC, TH)
        assert d.speech is (d.prob >= TH.vad_threshold)
        assert (d.speech_sec > 0) is d.speech


def test_speech_sec_sums_qualifying_runs_only():
    p = np.full(32, 0.1)
    p[0:10] = 0.9    # 10 pencere: sayılır
    p[12:15] = 0.9   # 3 pencere: sayılmaz
    p[20:28] = 0.9   # 8 pencere: sayılır
    assert decide(p, 1.0, TH).speech_sec == pytest.approx(18 * WINDOW_SEC)


def test_speech_sec_clipped_to_duration():
    # 0,5 sn ses → 16 pencere, sonuncusu 0,48–0,512 sn arası, dolgu 12 ms
    assert decide(np.full(16, 0.9), 0.5, TH).speech_sec == pytest.approx(0.5)


def test_chunk_shorter_than_min_speech_uses_all_windows():
    assert decide(np.full(3, 0.9), 0.09, TH).speech is True
    assert decide(np.array([0.9, 0.2, 0.9]), 0.09, TH).speech is False


def test_empty_probabilities():
    assert decide(np.zeros(0), 0.0, TH) == SpeechDecision(False, 0.0, 0.0)


def test_probabilities_are_clipped():
    assert decide(np.full(32, 1.2), 1.0, TH).prob == 1.0


# ---------- eşikler config.yaml'dan ----------

def test_config_yaml_has_d5_thresholds():
    th = AudioThresholds.from_config(get_settings().thresholds)
    assert th.vad_threshold == 0.5  # Silero varsayılanı (config.yaml gerekçesi)
    assert th.min_speech_sec == 0.25


@pytest.mark.parametrize(("audio", "match"), [
    ({"vad_threshold": None, "min_speech_sec": 0.25}, "vad_threshold"),
    ({"vad_threshold": 0.5}, "min_speech_sec"),
    ({"vad_threshold": 1.5, "min_speech_sec": 0.25}, "0 ile 1"),
    ({"vad_threshold": 0.5, "min_speech_sec": -1}, "negatif"),
])
def test_thresholds_must_be_configured(audio, match):
    with pytest.raises(ValueError, match=match):
        AudioThresholds.from_config({"audio": audio})
