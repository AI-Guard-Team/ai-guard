"""Deney 2 analizi (D7): kayıtların ölçümü (deney2.measure) ve tekrar oynatma aracının çağrılması (deney2.replay).

Gerçek kayıt yok: videolar PyAV ile geçici klasörde üretilir. Modeller sahte (test_frame_service.py ve
test_audio_service.py'deki sahteler); görüntü ve ses çözme gerçek kodla. Eşdeğerlik: aynı bayt, betikte ve uçta aynı
ölçüm (K-61, K-58'deki yöntem).
"""

import base64
import json
import subprocess
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import av
import cv2
import numpy as np
import pytest
from conftest import KEY
from test_audio_service import FakeSpeech
from test_frame_service import TH, FakeFace, FakePhone, png

from app.audio_service import AudioThresholds
from app.config import get_settings
from app.frame_service import FrameThresholds
from deney2 import measure, replay
from deney2.record_session import REPO_ROOT

EXAMPLE = Path(__file__).resolve().parent / "deney2_ornek"


@pytest.fixture
def thresholds(monkeypatch):
    settings = get_settings()
    for key, value in TH.items():
        monkeypatch.setitem(settings.thresholds["frame"], key, value)
    monkeypatch.setitem(settings.thresholds["audio"], "vad_threshold", 0.5)
    monkeypatch.setitem(settings.thresholds["audio"], "min_speech_sec", 0.25)
    t = settings.thresholds
    return FrameThresholds.from_config(t), AudioThresholds.from_config(t)


def fake_models():
    return SimpleNamespace(face=FakeFace(), phone=FakePhone(), speech=FakeSpeech())


# ---------- servisle eşdeğerlik ----------

@pytest.mark.parametrize("kwargs", [
    {}, {"faces": 0}, {"faces": 2}, {"yaw": 45}, {"pitch": -25}, {"phone": 0.8}, {"pose": False},
])
def test_frame_measurement_equals_service_endpoint(client, thresholds, kwargs):
    frame_b64 = png(**kwargs)
    models = fake_models()
    client.app.state.models = models
    body = client.post("/internal/analyze/frame", headers=KEY, json={
        "sessionId": "s1", "frame": frame_b64, "ts": "2026-12-01T10:00:00Z", "tasks": ["face", "pose", "phone"],
    }).json()
    line = measure.frame_line(1.0, measure.measure_frame(fake_models(), base64.b64decode(frame_b64), thresholds[0]))
    for key in ("faceCount", "yaw", "pitch", "gazeAway", "phone"):
        assert line[key] == body[key], key


def test_invalid_frame_is_marked_not_raised(thresholds):
    assert measure.measure_frame(fake_models(), b"\xff\xd8\xffbozuk", thresholds[0]) is None


def test_audio_measurement_equals_service_endpoint(client, thresholds):
    t = np.arange(44100) / 44100
    chunk = measure.webm_opus_bytes((0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), 44100)
    models = fake_models()
    models.speech.probs = [0.1, 0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.9]
    client.app.state.models = models
    body = client.post("/internal/analyze/audio", headers=KEY, json={
        "sessionId": "s1", "chunk": base64.b64encode(chunk).decode(), "format": "webm", "ts": "2026-12-01T10:00:00Z",
    }).json()
    ours = fake_models()
    ours.speech.probs = models.speech.probs
    line = measure.audio_line(1.0, measure.measure_audio(ours, chunk, thresholds[1]))
    for key in ("speech", "prob", "speechSec", "durationSec"):
        assert line[key] == body[key], key
    assert body["speech"] is True
    assert body["durationSec"] == pytest.approx(1.0, abs=0.03)   # tarayıcı parçası gibi ~1 sn, 16 kHz'e indirilmiş


def test_jpeg_like_the_browser():
    rgb = np.zeros((720, 1280, 3), np.uint8)
    data = measure.jpeg_bytes(rgb)
    assert data[:3] == b"\xff\xd8\xff"
    assert cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR).shape[:2] == (360, 640)
    assert cv2.imdecode(np.frombuffer(measure.jpeg_bytes(rgb[:480, :640]), np.uint8),
                        cv2.IMREAD_COLOR).shape[:2] == (480, 640)


# ---------- sentetik video ----------

def make_video(path: Path, seconds: float = 4.5, bright_until: float = 1.5, rate: int = 44100) -> Path:
    """640×480 30 fps H.264 + stereo PCM. Kare parlak ise sahte yüz modeli 1 yüz, karanlıksa 0 yüz görür."""
    with av.open(str(path), "w") as out:
        vs = out.add_stream("libx264", rate=30)
        vs.width, vs.height, vs.pix_fmt = 640, 480, "yuv420p"
        a = out.add_stream("pcm_s16le", rate=rate)
        a.layout = "stereo"
        for i in range(round(seconds * 30)):
            img = np.full((480, 640, 3), 200 if i / 30 < bright_until else 20, np.uint8)
            f = av.VideoFrame.from_ndarray(img, format="rgb24")
            f.pts, f.time_base = i, Fraction(1, 30)
            for p in vs.encode(f):
                out.mux(p)
        for p in vs.encode(None):
            out.mux(p)
        x = (0.2 * np.sin(2 * np.pi * 220 * np.arange(round(rate * seconds)) / rate) * 32767).astype(np.int16)
        for j in range(0, len(x), 1024):
            block = np.ascontiguousarray(np.repeat(x[j:j + 1024], 2)[None, :])
            fr = av.AudioFrame.from_ndarray(block, format="s16", layout="stereo")
            fr.sample_rate, fr.pts = rate, j
            for p in a.encode(fr):
                out.mux(p)
        for p in a.encode(None):
            out.mux(p)
    return path


class BrightnessFace:
    def predict(self, image):
        from app.models.face_landmarks import Face, FaceBox, FaceLandmarksResult

        faces = () if image.mean() < 100 else (Face(FaceBox(10, 10, 100, 100), np.zeros((5, 2), np.float32),
                                                    1.0, 2.0, 0.0),)
        return FaceLandmarksResult(faces)


def video_models():
    return SimpleNamespace(face=BrightnessFace(), phone=FakePhone(), speech=FakeSpeech())


def test_one_frame_and_one_chunk_per_second_in_send_order(tmp_path, thresholds):
    video = make_video(tmp_path / "P07_temiz.mkv")
    models = video_models()
    m = measure.measure_video(models, video, *thresholds)

    assert m.duration_sec == 4.0
    assert [(ln["kind"], ln["t"]) for ln in m.lines] == [(k, float(t)) for t in range(1, 5) for k in ("audio", "frame")]
    frames = [ln for ln in m.lines if ln["kind"] == "frame"]
    assert [f["faceCount"] for f in frames] == [1, 0, 0, 0]   # 1. sn parlak, 2. sn'den sonra karanlık
    assert frames[0]["yaw"] == 1.0 and frames[0]["gazeAway"] is False and frames[1]["yaw"] is None
    assert all(f["phone"] is not None for f in frames)          # telefon her karede ölçülüyor
    # Her parça 16 kHz mono ~1 sn olarak modele ulaştı.
    assert len(models.speech.received) == 4
    assert all(abs(r.n - 16000) < 600 and r.ndim == 1 for r in models.speech.received)


def test_progress_reports_every_line(tmp_path, thresholds):
    video = make_video(tmp_path / "P07_temiz.mkv", seconds=3.2)
    seen = []
    measure.measure_video(video_models(), video, *thresholds, progress=lambda done, total: seen.append((done, total)))
    assert seen[-1] == (6, 6) and len(seen) == 6


# ---------- önbellek ----------

def fp(tmp_path, **override):
    model_dir = tmp_path / "models"
    model_dir.mkdir(exist_ok=True)
    for f in measure.MODEL_FILES:
        (model_dir / f).write_bytes(f.encode())
    thresholds = {"frame": {"gaze_yaw_deg": 30}, "audio": {"vad_threshold": 0.5}, **override}
    return measure.fingerprint(thresholds, model_dir)


def test_completed_measurement_is_reused_until_something_changes(tmp_path, thresholds):
    video = make_video(tmp_path / "P07_temiz.mkv", seconds=2.2)
    f = fp(tmp_path)
    path = measure.measure_session(video_models(), video, "P07_temiz", f, *thresholds)
    assert path == tmp_path / "P07_temiz_olcum.jsonl"
    assert not path.with_name(path.name + ".tmp").exists()
    assert measure.is_current(path, video, f)
    assert not measure.is_current(path, video, fp(tmp_path, frame={"gaze_yaw_deg": 25}))   # eşik değişti
    (tmp_path / "models" / "yolo11n.onnx").write_bytes(b"baska")
    assert not measure.is_current(path, video, measure.fingerprint(
        {"frame": {"gaze_yaw_deg": 30}, "audio": {"vad_threshold": 0.5}}, tmp_path / "models"))   # model değişti
    video.write_bytes(video.read_bytes() + b"\0")
    assert not measure.is_current(path, video, f)                                                # video değişti


def test_file_without_end_line_is_incomplete(tmp_path):
    path = tmp_path / "P07_temiz_olcum.jsonl"
    path.write_text(json.dumps({"kind": "header", "sessionId": "P07_temiz"}) + "\n", encoding="utf-8")
    assert measure.read_header(path) is None
    path.write_text("bozuk\n", encoding="utf-8")
    assert measure.read_header(path) is None
    assert measure.read_header(tmp_path / "yok.jsonl") is None


# ---------- Python ↔ C# sözleşmesi (ortak örnek dosya) ----------

def test_example_measurement_has_the_fields_measure_writes():
    lines = [json.loads(ln) for ln in (EXAMPLE / "olcum.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines[0]["kind"] == "header" and lines[0]["version"] == measure.MEASURE_VERSION
    assert lines[-1]["kind"] == "end"
    written_frame = set(measure.frame_line(1.0, SimpleNamespace(face_count=1, yaw=0.0, pitch=0.0, gaze_away=False,
                                                                phone=SimpleNamespace(detected=False, confidence=0.1))))
    written_audio = set(measure.audio_line(1.0, SimpleNamespace(speech=False, prob=0.1, speech_sec=0.0,
                                                                duration_sec=1.0)))
    for ln in lines[1:-1]:
        if ln["status"] == "ok":
            assert set(ln) == (written_frame if ln["kind"] == "frame" else written_audio)


def test_example_system_csv_is_readable_as_labels():
    events = replay.read_system(EXAMPLE / "sistem.csv", "P01_senaryolu_A")
    assert [e.event_type for e in events] == ["SPEECH", "FACE_MISSING", "GAZE_AWAY", "SPEECH", "MULTIPLE_FACES",
                                              "PHONE", "GAZE_AWAY"]


# ---------- replay.run ----------

def test_replay_runs_dotnet_once_from_api_folder(tmp_path):
    calls = []
    pairs = [(tmp_path / "P07_temiz_olcum.jsonl", tmp_path / "P07_temiz_sistem.csv"),
             (tmp_path / "P08_temiz_olcum.jsonl", tmp_path / "P08_temiz_sistem.csv")]

    def runner(cmd, **kw):
        calls.append((cmd, kw["cwd"]))
        out = "  Derleniyor...\n" + "\n".join(json.dumps({"sessionId": p.name[:9], "output": str(s),
                                                         "events": {"SPEECH": 1}, "other": {}}) for p, s in pairs)
        return subprocess.CompletedProcess(cmd, 0, out, "")

    result = replay.run(pairs, runner=runner)
    assert len(calls) == 1 and calls[0][1] == REPO_ROOT / "api"
    assert calls[0][0][:2] == ["dotnet", "run"] and calls[0][0][-4:] == [str(p) for pair in pairs for p in pair]
    assert set(result) == {"P07_temiz", "P08_temiz"} and result["P07_temiz"].events == {"SPEECH": 1}


def test_replay_errors(tmp_path):
    pair = [(tmp_path / "a.jsonl", tmp_path / "a.csv")]

    def failing(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 1, "", "HATA: a.jsonl satır 3: zamanlar artan sırada olmalı")

    with pytest.raises(replay.ReplayError, match="artan sırada"):
        replay.run(pair, runner=failing)

    def missing(cmd, **kw):
        raise FileNotFoundError("dotnet")

    with pytest.raises(replay.ReplayError, match=".NET 8"):
        replay.run(pair, runner=missing)
    assert replay.run([], runner=missing) == {}
