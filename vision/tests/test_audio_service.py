"""D5: /internal/analyze/audio ucu, sahte Silero ile (app.state.models). Ses çözme gerçek kodla (PyAV) yapılır.

Sahte model aldığı sesin özetini kaydeder ve testin verdiği pencere olasılıklarını döner. Çözmenin ayrıntıları
test_audio_decode.py'de, karar kuralı test_audio_decision.py'de, gerçek modelle konuşma/sessizlik
test_audio_real.py'de; burada uç: yanıt, config'den eşikler, hatalar, anahtar, diske yazmama, günlük.
"""

import base64
import gc
import logging
import os
import weakref
from types import SimpleNamespace

import numpy as np
import pytest
from audio_helpers import (
    b64,
    forbid_disk_writes,
    silence,
    sine,
    wav_bytes,
    webm_bytes,
    white_noise,
)
from conftest import KEY

from app import audio_service
from app.audio import MAX_AUDIO_B64
from app.config import get_settings
from app.models.speech_detector import SAMPLE_RATE, WINDOW_SEC, SpeechResult, windows

TS = "2026-11-24T10:15:30.000Z"


# ---------- sahte model ----------

class FakeSpeech:
    """Pencere başına olasılığı testten alır (verilmezse hepsi 0,1); aldığı sesin özetini saklar, sesi değil."""

    def __init__(self):
        self.calls = 0
        self.probs = None
        self.received = []  # (örnek sayısı, dtype, ndim)

    def predict(self, audio):
        self.calls += 1
        a = np.asarray(audio)
        self.received.append(SimpleNamespace(n=a.size, dtype=a.dtype, ndim=a.ndim))
        n = len(windows(a))
        probs = np.full(n, 0.1, np.float32) if self.probs is None else np.resize(np.asarray(self.probs, np.float32), n)
        return SpeechResult(probs, a.size / SAMPLE_RATE)


@pytest.fixture
def fake(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setitem(settings.thresholds["audio"], "vad_threshold", 0.5)
    monkeypatch.setitem(settings.thresholds["audio"], "min_speech_sec", 0.25)
    models = SimpleNamespace(speech=FakeSpeech())
    client.app.state.models = models
    return models.speech


def analyze(client, chunk, fmt="wav", headers=KEY, **extra):
    body = {"sessionId": "s1", "chunk": chunk, "format": fmt, "ts": TS, **extra}
    return client.post("/internal/analyze/audio", json=body, headers=headers)


def ok(client, chunk, fmt="wav"):
    r = analyze(client, chunk, fmt)
    assert r.status_code == 200, r.json()
    return r.json()


def error_code(r) -> str:
    return r.json()["error"]["code"]


ONE_SEC_WAV = b64(wav_bytes(white_noise(-40)))


# ---------- yanıt ----------

def test_response_fields(client, fake):
    body = ok(client, ONE_SEC_WAV)
    assert set(body) == {"sessionId", "ts", "speech", "prob", "speechSec", "durationSec", "processingMs"}
    assert body["sessionId"] == "s1" and body["ts"] == TS
    assert body["speech"] is False and body["prob"] == pytest.approx(0.1) and body["speechSec"] == 0.0
    assert body["durationSec"] == pytest.approx(1.0)
    assert isinstance(body["processingMs"], int) and body["processingMs"] >= 0
    assert fake.calls == 1


def test_speech_response(client, fake):
    fake.probs = [0.9] * 32
    body = ok(client, ONE_SEC_WAV)
    assert body["speech"] is True and body["prob"] == pytest.approx(0.9)
    assert body["speechSec"] == pytest.approx(1.0)  # son pencerenin dolgusu sayılmıyor (32 × 32 ms = 1,024 sn)


def test_single_noisy_window_is_not_speech(client, fake):
    fake.probs = [0.1] * 10 + [1.0] + [0.1] * 21
    body = ok(client, ONE_SEC_WAV)
    assert body["speech"] is False and body["prob"] == pytest.approx(0.1) and body["speechSec"] == 0.0


@pytest.mark.parametrize(("fmt", "chunk"), [
    ("wav", b64(wav_bytes(np.stack([sine(440, rate=48000)] * 2), 48000))),
    ("webm", b64(webm_bytes(np.stack([sine(440, rate=48000)] * 2), 48000))),
])
def test_model_receives_16k_mono_float(client, fake, fmt, chunk):
    body = ok(client, chunk, fmt)
    got = fake.received[-1]
    assert got.ndim == 1 and got.dtype == np.float32 and got.n == pytest.approx(SAMPLE_RATE, abs=512)
    assert body["durationSec"] == pytest.approx(got.n / SAMPLE_RATE)


def test_each_request_is_independent(client, fake):
    # Vision durumsuz: aynı parça iki kez aynı sonucu verir, model her istekte baştan çalışır (Silero durumu
    # SpeechDetector.predict içinde her çağrıda sıfırlanıyor; test_model_processing.py).
    first, second = ok(client, ONE_SEC_WAV), ok(client, ONE_SEC_WAV)
    first.pop("processingMs"), second.pop("processingMs")
    assert first == second
    assert fake.calls == 2


# ---------- eşikler config.yaml'dan ----------

def test_vad_threshold_read_from_config(client, fake, monkeypatch):
    fake.probs = [0.6] * 32
    assert ok(client, ONE_SEC_WAV)["speech"] is True
    monkeypatch.setitem(get_settings().thresholds["audio"], "vad_threshold", 0.7)
    body = ok(client, ONE_SEC_WAV)
    assert body["speech"] is False and body["prob"] == pytest.approx(0.6) and body["speechSec"] == 0.0


def test_min_speech_sec_read_from_config(client, fake, monkeypatch):
    fake.probs = [0.1] * 10 + [0.9] * 5 + [0.1] * 17  # 5 pencere ≈ 0,16 sn
    assert ok(client, ONE_SEC_WAV)["speech"] is False
    monkeypatch.setitem(get_settings().thresholds["audio"], "min_speech_sec", 0.15)
    assert ok(client, ONE_SEC_WAV)["speech"] is True


# ---------- hatalar ve sınırlar ----------

@pytest.mark.parametrize(("chunk", "fmt"), [
    ("bu base64 değil!", "wav"),
    (b64(b"merhaba dunya"), "webm"),
    (b64(wav_bytes(silence())), "webm"),                 # WAV içeriği, webm denmiş
    (b64(wav_bytes(np.zeros(0, np.float32))), "wav"),    # boş ses
    (b64(wav_bytes(silence(11, 8000), 8000, 1)), "wav"),  # 10 sn'den uzun
])
def test_invalid_audio(client, fake, chunk, fmt):
    r = analyze(client, chunk, fmt)
    assert r.status_code == 422 and error_code(r) == "INVALID_AUDIO", r.json()
    assert fake.calls == 0  # çözülemeyen seste model çalışmıyor


def test_base64_size_limit(client, fake):
    r = analyze(client, "A" * (MAX_AUDIO_B64 + 4))
    assert r.status_code == 422 and error_code(r) == "VALIDATION_ERROR"
    # Tam sınırdaki istek şemadan geçer (içerik ses olmadığı için INVALID_AUDIO).
    r = analyze(client, "A" * MAX_AUDIO_B64)
    assert r.status_code == 422 and error_code(r) == "INVALID_AUDIO"


def test_largest_api_chunk_is_accepted(client, fake):
    # api'nin kabul ettiği en büyük WAV (256 KiB) servis tarafından da kabul edilmeli.
    n = (256 * 1024 - 44) // 2
    data = wav_bytes(white_noise(-30, seconds=n / 16000))
    assert len(data) == 256 * 1024
    assert ok(client, b64(data))["durationSec"] == pytest.approx(n / 16000)


@pytest.mark.parametrize("body", [
    {"chunk": ONE_SEC_WAV, "format": "mp3", "ts": TS, "sessionId": "s1"},
    {"chunk": ONE_SEC_WAV, "ts": TS, "sessionId": "s1"},
    {"chunk": "", "format": "wav", "ts": TS, "sessionId": "s1"},
    {"chunk": ONE_SEC_WAV, "format": "wav", "ts": TS, "sessionId": ""},
])
def test_request_validation(client, fake, body):
    r = client.post("/internal/analyze/audio", json=body, headers=KEY)
    assert r.status_code == 422 and error_code(r) == "VALIDATION_ERROR"


@pytest.mark.parametrize("headers", [{}, {"X-Service-Key": "yanlis"}])
def test_service_key_required(client, fake, headers):
    r = analyze(client, ONE_SEC_WAV, headers=headers)
    assert r.status_code == 401 and error_code(r) == "UNAUTHORIZED"
    assert fake.calls == 0


def test_models_not_ready(client):
    client.app.state.models = None
    r = analyze(client, ONE_SEC_WAV)
    assert r.status_code == 503 and error_code(r) == "MODELS_NOT_READY"


# ---------- ses diske yazılmıyor, bellekte tutulmuyor ----------

@pytest.mark.parametrize("fmt", ["wav", "webm"])
def test_audio_never_touches_disk(client, fake, monkeypatch, tmp_path, fmt):
    chunk = b64(wav_bytes(sine(440, rate=48000), 48000) if fmt == "wav" else webm_bytes(sine(440)))
    forbid_disk_writes(monkeypatch, tmp_path)
    cwd_before = set(os.listdir("."))
    assert ok(client, chunk, fmt)["durationSec"] == pytest.approx(1.0, abs=WINDOW_SEC)
    assert list(tmp_path.iterdir()) == []
    assert set(os.listdir(".")) == cwd_before


def test_decoded_audio_is_released_after_request(client, fake, monkeypatch):
    refs = []
    real_decode = audio_service.decode_base64

    def tracking_decode(value, fmt):
        audio = real_decode(value, fmt)
        refs.append(weakref.ref(audio))
        return audio

    monkeypatch.setattr(audio_service, "decode_base64", tracking_decode)
    ok(client, ONE_SEC_WAV)
    gc.collect()
    assert len(refs) == 1 and refs[0]() is None


# ---------- günlük (KVKK) ----------

def test_log_has_only_endpoint_code_and_duration(client, fake, caplog):
    fake.probs = [0.9] * 32
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        analyze(client, ONE_SEC_WAV, sessionId="oturum-42")
        analyze(client, base64.b64encode(b"bozuk").decode())
    messages = [r.getMessage() for r in caplog.records if r.getMessage().startswith("/internal/analyze/audio")]
    assert len(messages) == 2
    assert messages[0].startswith("/internal/analyze/audio OK ")
    assert messages[1].startswith("/internal/analyze/audio INVALID_AUDIO ")
    for m in messages:
        assert m.endswith(" ms") and len(m.split()) == 4  # uç, kod, süre, "ms"; ses, olasılık, oturum yok
    assert not any("oturum-42" in r.getMessage() or "0.9" in r.getMessage() for r in caplog.records)
