"""D5 kabul testleri, gerçek Silero ile ("models" işaretli). Model ya da test kaydı yoksa (CI) atlanır.

    cd vision
    python scripts/download_models.py                # silero_vad.onnx (+ diğer modeller)
    python scripts/download_models.py --test-audio   # tests/_data/silero_test.wav (Silero deposu, MIT)
    pytest -q tests/test_audio_real.py

Konuşma örneği Silero VAD deposunun kendi 60 sn'lik test kaydı; ses repoya eklenmez (CONTRIBUTING.md). Kayıt 1 sn'lik
parçalara bölünüp tarayıcının gönderdiği gibi WAV ve WebM/Opus olarak uca gönderilir.

Etiketler: kaydın tamamı Silero'dan tek akış olarak (durum pencereden pencereye taşınarak, tam bağlamla) geçirilir.
Pencerelerinin en az yarısı ≥ 0,5 olan saniye "konuşma", hiçbir penceresi 0,5'e ulaşmayan saniye "sessiz" (oda sesi);
ikisi arası (kelime kuyruğu) dışarıda bırakılır. Servis ise her parçayı bağımsız, durumu sıfırlayarak ve 250 ms
kuralıyla değerlendirir; testler bu yolun referansla aynı sonuca vardığını sınar. Sessizlik ve gürültüler kodda
üretilir (audio_helpers).
"""

from types import SimpleNamespace

import numpy as np
import pytest
from audio_helpers import (
    TEST_WAV,
    b64,
    brown_noise,
    clicks,
    encode,
    mains_hum,
    pink_noise,
    read_test_wav,
    silence,
    typing,
    webm_bytes,
    white_noise,
)
from conftest import KEY, REAL_MODEL_DIR

from app.models.speech_detector import SAMPLE_RATE, WINDOW, SpeechDetector

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(not (REAL_MODEL_DIR / "silero_vad.onnx").is_file(), reason=f"silero_vad.onnx yok ({REAL_MODEL_DIR})"),
    pytest.mark.skipif(not TEST_WAV.is_file(), reason="test kaydı yok: python scripts/download_models.py --test-audio"),
]

FORMATS = ["wav", "webm"]

NOISES = {
    "dijital sessizlik": lambda: silence(),
    "beyaz -60 dBFS": lambda: white_noise(-60),
    "beyaz -45 dBFS": lambda: white_noise(-45),
    "beyaz -30 dBFS": lambda: white_noise(-30),
    "pembe -45 dBFS": lambda: pink_noise(-45),
    "pembe -30 dBFS": lambda: pink_noise(-30),
    "kahverengi -40 dBFS": lambda: brown_noise(-40),
    "kahverengi -30 dBFS": lambda: brown_noise(-30),
    "50 Hz uğultu -40 dBFS": lambda: mains_hum(-40),
    "50 Hz uğultu -30 dBFS": lambda: mains_hum(-30),
    "tek tıklama": lambda: clicks([0.5]),
    "klavye": lambda: typing(),
}


@pytest.fixture(scope="module")
def models():
    # Ses ucu yalnızca Silero'yu kullanıyor; diğer modeller (MediaPipe vb.) yüklenmiyor.
    return SimpleNamespace(speech=SpeechDetector(REAL_MODEL_DIR))


@pytest.fixture(scope="module")
def recording():
    return read_test_wav()


@pytest.fixture(scope="module")
def labels(recording):
    probs = SpeechDetector(REAL_MODEL_DIR).predict(recording).probabilities
    per_sec = SAMPLE_RATE / WINDOW
    out = {}
    for s in range(len(recording) // SAMPLE_RATE):
        seg = probs[int(s * per_sec):int((s + 1) * per_sec)]
        out[s] = "speech" if (seg >= 0.5).mean() >= 0.5 else "silent" if seg.max() < 0.5 else "mixed"
    return out


@pytest.fixture
def real(client, models):
    # config.yaml'daki gerçek eşikler (vad_threshold 0,5, min_speech_sec 0,25) kullanılıyor.
    client.app.state.models = models
    return client


def analyze(client, samples, fmt, rate=SAMPLE_RATE):
    body = {"sessionId": "s1", "chunk": b64(encode(samples, fmt, rate)), "format": fmt, "ts": "2026-11-24T10:15:30Z"}
    r = client.post("/internal/analyze/audio", json=body, headers=KEY)
    assert r.status_code == 200, r.json()
    return r.json()


def second(recording, s):
    return recording[s * SAMPLE_RATE:(s + 1) * SAMPLE_RATE]


def test_reference_labels_cover_the_recording(labels):
    counts = {k: sum(v == k for v in labels.values()) for k in ("speech", "silent", "mixed")}
    assert counts["speech"] >= 40 and counts["silent"] >= 3, counts


@pytest.mark.parametrize("fmt", FORMATS)
def test_speech_chunks_are_detected(real, recording, labels, fmt):
    speech = [s for s, label in labels.items() if label == "speech"]
    missed = [s for s in speech if not analyze(real, second(recording, s), fmt)["speech"]]
    assert missed == [], f"{len(missed)}/{len(speech)} konuşma parçası kaçtı: {missed}"


@pytest.mark.parametrize("fmt", FORMATS)
def test_room_noise_in_recording_is_not_speech(real, recording, labels, fmt):
    silent = [s for s, label in labels.items() if label == "silent"]
    alarms = [s for s in silent if analyze(real, second(recording, s), fmt)["speech"]]
    assert alarms == [], f"oda sesinde yanlış alarm: {alarms}"


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("name", list(NOISES))
def test_no_false_alarm_on_silence_and_noise(real, name, fmt):
    body = analyze(real, NOISES[name](), fmt)
    assert body["speech"] is False and body["speechSec"] == 0.0
    assert body["prob"] < 0.5


def test_wav_and_webm_reach_the_same_decision(real, recording):
    differ = []
    for s in range(len(recording) // SAMPLE_RATE):
        chunk = second(recording, s)
        if analyze(real, chunk, "wav")["speech"] != analyze(real, chunk, "webm")["speech"]:
            differ.append(s)
    assert differ == []


def test_speech_response_values(real, recording, labels):
    s = next(s for s, label in labels.items() if label == "speech")
    body = analyze(real, second(recording, s), "wav")
    assert body["speech"] is True and 0.5 <= body["prob"] <= 1.0
    assert 0.25 <= body["speechSec"] <= body["durationSec"] == pytest.approx(1.0)


def test_browser_like_48k_stereo_webm(real, recording, labels):
    # Tarayıcı Opus'u 48 kHz kaydediyor, mikrofona göre stereo gelebiliyor.
    s = next(s for s, label in labels.items() if label == "speech")
    x = np.interp(np.arange(48000) / 3, np.arange(SAMPLE_RATE), second(recording, s)).astype(np.float32)
    body = {"sessionId": "s1", "chunk": b64(webm_bytes(np.stack([x, x]), 48000)), "format": "webm", "ts": "t"}
    r = real.post("/internal/analyze/audio", json=body, headers=KEY)
    assert r.status_code == 200 and r.json()["speech"] is True


def test_no_state_carried_between_requests(real, recording, labels):
    speech = next(s for s, label in labels.items() if label == "speech")
    silent = next(s for s, label in labels.items() if label == "silent")
    fresh = analyze(real, second(recording, silent), "wav")
    analyze(real, second(recording, speech), "wav")
    after_speech = analyze(real, second(recording, silent), "wav")
    assert after_speech["speech"] is False
    assert after_speech["prob"] == pytest.approx(fresh["prob"], abs=1e-6)
