"""D5: ses çözme (app/audio.py). WAV ve WebM/Opus → 16 kHz mono float32, bellekte; hatalar INVALID_AUDIO.

Ses kodda üretilir (audio_helpers); repoya ses dosyası girmez. Uç üzerinden testler test_audio_service.py'de.
"""

import io
import os

import av
import numpy as np
import pytest
from audio_helpers import (
    b64,
    float_wav_bytes,
    forbid_disk_writes,
    silence,
    sine,
    wav_bytes,
    webm_bytes,
    white_noise,
)

from app.audio import (
    MAX_AUDIO_B64,
    MAX_AUDIO_SEC,
    decode_base64,
    decode_bytes,
    has_signature,
)
from app.errors import ServiceError
from app.models.speech_detector import SAMPLE_RATE, WINDOW


def dominant_hz(x: np.ndarray, rate: int = SAMPLE_RATE) -> float:
    mid = x[len(x) // 8: -len(x) // 8]
    spectrum = np.abs(np.fft.rfft(mid * np.hanning(mid.size)))
    return float(np.argmax(spectrum) * rate / mid.size)


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x[len(x) // 8: -len(x) // 8] ** 2)))


def invalid(data_or_b64, fmt: str) -> ServiceError:
    with pytest.raises(ServiceError) as e:
        if isinstance(data_or_b64, str):
            decode_base64(data_or_b64, fmt)
        else:
            decode_bytes(data_or_b64, fmt)
    assert e.value.status == 422 and e.value.code == "INVALID_AUDIO"
    return e.value


# ---------- 16 kHz mono dönüşümü ----------

@pytest.mark.parametrize("rate", [8000, 16000, 22050, 44100, 48000])
def test_wav_resampled_to_16k_mono_float(rate):
    got = decode_bytes(wav_bytes(sine(440, rate=rate), rate), "wav")
    assert got.ndim == 1 and got.dtype == np.float32
    assert got.size == pytest.approx(SAMPLE_RATE, abs=2)
    assert dominant_hz(got) == pytest.approx(440, abs=2)
    assert rms(got) == pytest.approx(0.3 / np.sqrt(2), rel=0.02)  # genlik korunuyor


def test_16k_mono_wav_passes_through_unchanged():
    x = white_noise(-20, seed=3)
    np.testing.assert_allclose(decode_bytes(wav_bytes(x), "wav"), x, atol=1 / 32767)  # yalnızca 16 bit nicemleme


def test_stereo_is_averaged_with_equal_weight():
    left = sine(440, rate=48000, amp=0.4)
    got = decode_bytes(wav_bytes(np.stack([left, np.zeros_like(left)]), 48000), "wav")
    assert got.size == SAMPLE_RATE
    # Ortalama: genlik 0,2. FFmpeg'in kendi mono indirmesi −3 dB ile toplardı (≈ 0,28).
    assert rms(got) == pytest.approx(0.2 / np.sqrt(2), rel=0.02)


def test_identical_stereo_channels_keep_level():
    x = sine(440, rate=48000)
    assert rms(decode_bytes(wav_bytes(np.stack([x, x]), 48000), "wav")) == pytest.approx(0.3 / np.sqrt(2), rel=0.02)


@pytest.mark.parametrize("sampwidth", [1, 2, 3, 4])
def test_integer_wav_sample_widths(sampwidth):
    got = decode_bytes(wav_bytes(sine(440, rate=44100), 44100, sampwidth), "wav")
    assert dominant_hz(got) == pytest.approx(440, abs=2) and rms(got) == pytest.approx(0.212, rel=0.03)


def test_float_wav():
    got = decode_bytes(float_wav_bytes(np.stack([sine(440, seconds=0.5, rate=48000)] * 2), 48000), "wav")
    assert got.size == SAMPLE_RATE // 2 and dominant_hz(got) == pytest.approx(440, abs=4)


@pytest.mark.parametrize(("channels", "rate"), [(1, 48000), (2, 48000), (1, 16000), (2, 44100)])
def test_webm_opus_resampled_to_16k_mono(channels, rate):
    x = sine(440, rate=rate)
    got = decode_bytes(webm_bytes(np.stack([x] * channels) if channels == 2 else x, rate), "webm")
    assert got.ndim == 1 and got.dtype == np.float32
    assert got.size == pytest.approx(SAMPLE_RATE, abs=WINDOW)  # Opus kodlayıcı gecikmesi bir pencereden az
    assert dominant_hz(got) == pytest.approx(440, abs=2)
    assert rms(got) == pytest.approx(0.3 / np.sqrt(2), rel=0.1)


def test_wav_and_webm_give_same_length():
    x = white_noise(-30, seed=5)
    assert decode_bytes(webm_bytes(x), "webm").size == pytest.approx(decode_bytes(wav_bytes(x), "wav").size,
                                                                     abs=WINDOW)


def test_samples_are_clipped_to_unit_range():
    assert decode_bytes(float_wav_bytes(np.full(1600, 3.0, np.float32)), "wav").max() == pytest.approx(1.0)


def test_signature_must_match_format():
    wav, webm = wav_bytes(silence()), webm_bytes(silence())
    assert has_signature(wav, "wav") and has_signature(webm, "webm")
    assert not has_signature(wav, "webm") and not has_signature(webm, "wav") and not has_signature(wav, "mp3")


# ---------- hatalar ve sınırlar ----------

@pytest.mark.parametrize(("chunk", "fmt"), [
    ("bu base64 değil!", "wav"),
    (b64(b"merhaba dunya"), "wav"),
    (b64(b"merhaba dunya"), "webm"),
    (b64(wav_bytes(silence())), "webm"),                       # WAV içeriği, webm denmiş
    (b64(webm_bytes(silence())), "wav"),                       # WebM içeriği, wav denmiş
    (b64(b"RIFF\x00\x00\x00\x00WAVE"), "wav"),                 # yalnızca imza
    (b64(wav_bytes(np.zeros(0, np.float32))), "wav"),          # başlık var, örnek yok
    (b64(wav_bytes(silence())[:30]), "wav"),                   # kesilmiş başlık
    (b64(b"\x1a\x45\xdf\xa3" + b"\x00" * 64), "webm"),         # EBML imzası, ardı bozuk
    (b64(webm_bytes(silence())[:40]), "webm"),                 # kesilmiş WebM başlığı
    (b64(float_wav_bytes(np.array([0.0, np.nan] * 800, np.float32))), "wav"),  # sonlu olmayan örnek
    (b64(wav_bytes(silence())), "mp3"),                        # şema bunu engeller; çözücü de reddeder
])
def test_invalid_audio(chunk, fmt):
    invalid(chunk, fmt)


def test_non_pcm_wav_codec_rejected():
    buf = io.BytesIO()
    with av.open(buf, "w", format="wav") as out:
        stream = out.add_stream("adpcm_ms", rate=16000, layout="mono")
        frame = av.AudioFrame.from_ndarray((sine(440) * 32767).astype(np.int16)[None], format="s16", layout="mono")
        frame.sample_rate = 16000
        for packet in [*stream.encode(frame), *stream.encode(None)]:
            out.mux(packet)
    data = buf.getvalue()
    assert data[8:12] == b"WAVE"
    assert "adpcm" in invalid(data, "wav").message


def test_duration_limit_wav():
    # 8 kHz 8 bit: 11 sn ≈ 88 KB, boyut sınırının altında ama süre sınırının üstünde.
    ok = decode_bytes(wav_bytes(silence(MAX_AUDIO_SEC - 0.5, 8000), 8000, 1), "wav")
    assert ok.size == pytest.approx((MAX_AUDIO_SEC - 0.5) * SAMPLE_RATE, abs=2)
    invalid(wav_bytes(silence(MAX_AUDIO_SEC + 1, 8000), 8000, 1), "wav")


def test_duration_limit_webm():
    invalid(webm_bytes(silence(MAX_AUDIO_SEC + 1), bitrate=6000), "webm")


def test_largest_api_chunk_decodes():
    # api'nin kabul ettiği en büyük WAV (256 KiB) base64'te tam şema sınırında ve süre sınırının altında.
    n = (256 * 1024 - 44) // 2
    data = wav_bytes(white_noise(-30, seconds=n / 16000))
    assert len(data) == 256 * 1024 and len(b64(data)) == MAX_AUDIO_B64 == 349_528
    assert decode_base64(b64(data), "wav").size == n


# ---------- ses diske yazılmıyor ----------

@pytest.mark.parametrize("fmt", ["wav", "webm"])
def test_decoding_never_touches_disk(monkeypatch, tmp_path, fmt):
    chunk = b64(wav_bytes(sine(440, rate=48000), 48000) if fmt == "wav" else webm_bytes(sine(440)))
    forbid_disk_writes(monkeypatch, tmp_path)
    cwd_before = set(os.listdir("."))
    assert decode_base64(chunk, fmt).size == pytest.approx(SAMPLE_RATE, abs=WINDOW)
    assert list(tmp_path.iterdir()) == []
    assert set(os.listdir(".")) == cwd_before
