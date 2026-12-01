"""Deney 2 kayıt yazıcısı ve kayıt kontrolü (D3). Kayıt kullanılmaz: kareler ve ses kodda üretilir, geçici klasöre
yazılır."""

import av
import numpy as np
import pytest

from deney2 import check_recording as cr
from deney2.record_session import MediaWriter

RATE, FPS, SIZE = 44100, 30, (640, 480)
FLASH_AT = 1.5  # "alkış" anı: karede parlama, seste tık


def make_recording(path, duration=3.0, audio_shift=0.0, click=True, drop=(), burst=False, audio_drop=()):
    writer = MediaWriter(path)
    writer.add_video(*SIZE)
    writer.add_audio(RATE, "mono")
    flash_frame = round(FLASH_AT * FPS)
    for i in range(round(duration * FPS)):
        if i in drop:
            continue
        k = i - flash_frame
        level = 20 if k < 0 else 255 if k < 3 else max(20, 255 - 20 * (k - 2))  # ani parlama, yavaş sönme
        image = np.full((SIZE[1], SIZE[0], 3), level, np.uint8)
        writer.write_video(av.VideoFrame.from_ndarray(image, format="rgb24"), i / FPS)
    rng = np.random.default_rng(0)
    total = int(duration * RATE)
    signal = rng.normal(0, 0.001, total)
    clicks = [FLASH_AT + audio_shift] if click else []
    if burst:  # art arda alkış: 0,22 sn arayla 8 darbe
        clicks = [FLASH_AT + audio_shift + 0.22 * k for k in range(8)]
    for t in clicks:
        at = int(t * RATE)
        signal[at:at + int(0.02 * RATE)] = 0.8 * np.sign(rng.normal(size=int(0.02 * RATE)))
    pcm = (np.clip(signal, -1, 1) * 32767).astype(np.int16)
    for n, start in enumerate(range(0, total, 1024)):
        if n in audio_drop:
            continue
        chunk = pcm[start:start + 1024]
        frame = av.AudioFrame.from_ndarray(chunk[None, :], format="s16", layout="mono")
        frame.sample_rate = RATE
        writer.write_audio(frame, start / RATE)
    writer.close()
    return writer


def test_writer_output_has_expected_format(tmp_path):
    path = tmp_path / "P00_deneme.mkv"
    writer = make_recording(path)
    stats = writer.stats()
    assert stats["video"]["frames"] == 90 and stats["video"]["avgFps"] == pytest.approx(30, abs=0.1)
    assert stats["audio"]["sampleRate"] == RATE
    with av.open(str(path)) as container:
        v = container.streams.video[0]
        a = container.streams.audio[0]
        assert (v.codec_context.width, v.codec_context.height) == SIZE
        assert v.codec_context.name in ("h264", "mpeg4")
        assert a.codec_context.name == "pcm_s16le" and a.codec_context.sample_rate == RATE


def test_synced_recording_passes_all_checks(tmp_path):
    path = tmp_path / "P00_deneme.mkv"
    make_recording(path)
    report = cr.analyze(path, {"session": "deneme", "plannedDurationSec": 3})
    assert report.ok, [c for c in report.checks if c.ok is False]
    assert (report.width, report.height) == SIZE
    assert report.avg_fps == pytest.approx(30, abs=0.1)
    assert report.dropped_frames == 0
    assert report.audio_drift_sec == pytest.approx(0, abs=0.01)
    assert len(report.claps) == 1
    assert report.clap_offset_sec == pytest.approx(0, abs=0.035)


def test_audio_shift_is_measured_and_fails(tmp_path):
    path = tmp_path / "kayik.mkv"
    make_recording(path, audio_shift=0.3)
    report = cr.analyze(path, {"session": "deneme"})
    assert report.clap_offset_sec == pytest.approx(0.3, abs=0.035)
    sync = next(c for c in report.checks if c.name == "Alkış senkronu")
    assert sync.ok is False and not report.ok


def test_dropped_frames_are_reported(tmp_path):
    path = tmp_path / "dusen.mkv"
    make_recording(path, drop=range(60, 66))
    report = cr.analyze(path)
    assert report.dropped_frames == 6
    assert next(c for c in report.checks if c.name == "Düşen kare").ok is False


def test_clap_bursts_are_not_used(tmp_path):
    path = tmp_path / "art-arda.mkv"
    make_recording(path, duration=4.0, burst=True)
    report = cr.analyze(path, {"session": "deneme"})
    assert report.claps == [] and report.clap_bursts == 1
    sync = next(c for c in report.checks if c.name == "Alkış senkronu")
    assert sync.ok is False and "art arda" in sync.detail


def test_dropped_audio_is_reported(tmp_path):
    path = tmp_path / "ses-bosluk.mkv"
    make_recording(path, audio_drop=range(40, 46))  # ~140 ms ses yok
    report = cr.analyze(path)
    assert report.audio_max_gap_sec == pytest.approx(6 * 1024 / RATE, abs=0.002)
    assert next(c for c in report.checks if c.name == "Ses sürekliliği").ok is False


def test_missing_clap_fails_only_in_trial(tmp_path):
    path = tmp_path / "alkissiz.mkv"
    make_recording(path, click=False)
    assert next(c for c in cr.analyze(path).checks if c.name == "Alkış senkronu").ok is None
    trial = cr.analyze(path, {"session": "deneme"})
    assert next(c for c in trial.checks if c.name == "Alkış senkronu").ok is False


def test_planned_duration_is_compared(tmp_path):
    path = tmp_path / "kisa.mkv"
    make_recording(path)
    report = cr.analyze(path, {"session": "temiz", "plannedDurationSec": 300})
    assert next(c for c in report.checks if c.name == "Planlanan süre").ok is False
