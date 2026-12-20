"""Deney 2 analizi (D7): bir kaydı tarayıcının gönderdiği biçimde ölçer ve `<session_id>_olcum.jsonl` yazar.

Tarayıcıdaki gibi (web/src/features/exam/mediaMonitor.ts, mediaCapture.ts; K-30, S-22):
- **Kare:** saniyede bir. k = 1, 2, … sn'de "zamanı ≤ k olan son kare" (label_session.FrameIndex.frame_at), en fazla
  640 px genişlik (kayıtlar 640×480), JPEG kalite 0,8. Görevler `face`, `pose` ve `phone`; `identity` yok (rıza
  metni, README D7 notu 7). Telefon **her karede** ölçülür; hangi ölçümün kullanılacağına (3 sn kuralı) API'nin
  kuralları karar verir (deney2.replay, K-61).
- **Ses:** 1 sn'lik parçalar; k. parça [k − 1, k) aralığı, k anında alınmış sayılır. Her parça tarayıcıdaki gibi kendi
  başına bir WebM/Opus dosyası (32 kbit/sn, 48 kHz, mono).
- Ölçüm servisin kendi fonksiyonlarıyla, aynı süreçte: app.frame_service.analyze ve app.audio_service.analyze (uçların
  çağırdığı fonksiyonlar). Eşikler config.yaml'dan; betik eşik değiştirmez. Eşdeğerlik testi:
  tests/test_deney2_measure.py.

Dosya satırları gönderim sırasıyla: her k için önce k. ses parçası, sonra k. kare. İlk satır başlık (oturum, süre,
ölçüm ayarları, config ve model dosyalarının sha256'sı, videonun boyutu ve değişme zamanı), son satır `end`.
Dosya önce `.tmp` olarak yazılır, bitince yerine konur; `end` satırı olmayan dosya yarımdır. Başlık uyuşuyorsa
ölçüm yeniden yapılmaz (önbellek).

Dosyada görüntü ve ses yok; yalnızca sayılar. Yine de kayıttan türetildiği için videonun yanında, şifreli diskte
durur; repo içine yazılmaz.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.errors import ServiceError

MEASURE_VERSION = 1           # AIGuard.Deney2Replay MeasurementFile.Version ile aynı
FRAME_INTERVAL_SEC = 1.0      # mediaMonitor.ts FRAME_INTERVAL_MS
AUDIO_CHUNK_SEC = 1.0         # mediaMonitor.ts AUDIO_CHUNK_MS
MAX_FRAME_WIDTH = 640         # mediaCapture.ts MAX_FRAME_WIDTH
JPEG_QUALITY = 80             # mediaCapture.ts JPEG_QUALITY = 0.8
OPUS_RATE = 48000
OPUS_BITRATE = 32000          # mediaCapture.ts audioBitsPerSecond
TASKS = frozenset({"face", "pose", "phone"})
MODEL_FILES = ("face_landmarker.task", "yolo11n.onnx", "silero_vad.onnx")  # ölçümde kullanılan modeller

Progress = Callable[[int, int], None]


def measurement_path(video: Path, session_id: str) -> Path:
    return video.with_name(f"{session_id}_olcum.jsonl")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(thresholds: dict, model_dir: Path) -> dict:
    """Ölçümü değiştirebilecek her şey: eşikler (frame, audio), model dosyaları ve ölçüm ayarları."""
    used = {k: thresholds.get(k) for k in ("frame", "audio")}
    return {
        "measureVersion": MEASURE_VERSION,
        "settings": {"frameIntervalSec": FRAME_INTERVAL_SEC, "audioChunkSec": AUDIO_CHUNK_SEC,
                     "maxFrameWidth": MAX_FRAME_WIDTH, "jpegQuality": JPEG_QUALITY, "audioFormat": "webm",
                     "opusBitrate": OPUS_BITRATE, "tasks": sorted(TASKS)},
        "thresholdsSha256": hashlib.sha256(json.dumps(used, sort_keys=True).encode()).hexdigest(),
        "models": {f: sha256_file(model_dir / f) for f in MODEL_FILES},
    }


def source_info(video: Path) -> dict:
    st = video.stat()
    return {"name": video.name, "size": st.st_size, "mtimeNs": st.st_mtime_ns}


def header(session_id: str, duration_sec: float, video: Path, fp: dict) -> dict:
    return {"kind": "header", "version": MEASURE_VERSION, "sessionId": session_id, "durationSec": duration_sec,
            "source": source_info(video), **fp}


def read_header(path: Path) -> dict | None:
    """Tamamlanmış dosyanın başlığı; dosya yoksa, okunamıyorsa ya da `end` satırı yoksa None."""
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if len(lines) < 2 or json.loads(lines[-1]).get("kind") != "end":
            return None
        first = json.loads(lines[0])
    except (OSError, ValueError):
        return None
    return first if first.get("kind") == "header" else None


def is_current(path: Path, video: Path, fp: dict) -> bool:
    """Ölçüm dosyası tamam ve aynı video, eşik, model ve ayarlarla mı üretilmiş."""
    h = read_header(path)
    return h is not None and h.get("source") == source_info(video) and all(h.get(k) == v for k, v in fp.items())


# ---------- Kodlama (tarayıcının yaptığı) ----------

def jpeg_bytes(rgb: np.ndarray) -> bytes:
    """Canvas'tan JPEG: genişlik MAX_FRAME_WIDTH'i aşarsa küçültülür, kalite 0,8."""
    import cv2

    h, w = rgb.shape[:2]
    if w > MAX_FRAME_WIDTH:
        scale = MAX_FRAME_WIDTH / w
        rgb = cv2.resize(rgb, (MAX_FRAME_WIDTH, round(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("JPEG kodlanamadı")
    return buf.tobytes()


def webm_opus_bytes(samples: np.ndarray, rate: int) -> bytes:
    """Mono float32 [-1, 1] → kendi başına tam bir WebM/Opus dosyası (MediaRecorder'ın her parçası gibi)."""
    import io

    import av

    frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(samples, dtype=np.float32)[None, :], format="fltp",
                                       layout="mono")
    frame.sample_rate = rate
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=OPUS_RATE)
    buf = io.BytesIO()
    with av.open(buf, "w", format="webm") as out:
        stream = out.add_stream("libopus", rate=OPUS_RATE, layout="mono")
        stream.bit_rate = OPUS_BITRATE
        for resampled in [*resampler.resample(frame), *resampler.resample(None)]:
            for packet in stream.encode(resampled):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


# ---------- Ölçüm ----------

def frame_line(t: float, result) -> dict:
    """frame_service.FrameResult → dosya satırı (uç yanıtının alanları; kanıt karesi ve süre yazılmaz)."""
    return {
        "kind": "frame", "t": t, "status": "ok", "faceCount": result.face_count,
        "yaw": result.yaw, "pitch": result.pitch, "gazeAway": result.gaze_away,
        "phone": None if result.phone is None else {"detected": result.phone.detected,
                                                    "confidence": result.phone.confidence},
    }


def audio_line(t: float, result) -> dict:
    return {"kind": "audio", "t": t, "status": "ok", "speech": result.speech, "prob": result.prob,
            "speechSec": result.speech_sec, "durationSec": result.duration_sec}


def measure_frame(models, jpeg: bytes, frame_th) -> object | None:
    """Uçtaki çağrının aynısı; çözülemeyen kare (INVALID_IMAGE) için None."""
    from app import frame_service

    try:
        return frame_service.analyze(models, _b64(jpeg), set(TASKS), None, frame_th)
    except ServiceError as e:
        if e.code == "INVALID_IMAGE":
            return None
        raise


def measure_audio(models, chunk: bytes, audio_th) -> object | None:
    from app import audio_service

    try:
        return audio_service.analyze(models, _b64(chunk), "webm", audio_th)
    except ServiceError as e:
        if e.code == "INVALID_AUDIO":
            return None
        raise


def tick_count(duration_sec: float) -> int:
    """Kaydın içinde kalan saniye sayısı (k = 1 … n); küçük yuvarlama payı."""
    return max(0, math.floor(duration_sec / FRAME_INTERVAL_SEC + 1e-6))


@dataclass
class SessionMeasurement:
    duration_sec: float
    lines: list[dict]


def measure_video(models, video: Path, frame_th, audio_th, progress: Progress | None = None) -> SessionMeasurement:
    """Videonun kare ve ses ölçümleri, gönderim sırasıyla."""
    import av

    from deney2.label_session import AudioTrack, FrameIndex

    index = FrameIndex.build(video)
    track = AudioTrack.load(video)
    duration = index.duration if track is None else min(index.duration, track.duration)
    n = tick_count(duration)
    total = 2 * n

    # Ses: [k − 1, k) parçaları.
    audio: dict[int, dict] = {}
    if track is not None:
        per = round(AUDIO_CHUNK_SEC * track.rate)
        for k in range(1, n + 1):
            pcm = track.samples[(k - 1) * per:k * per].astype(np.float32) / 32768.0
            result = measure_audio(models, webm_opus_bytes(pcm, track.rate), audio_th)
            t = k * AUDIO_CHUNK_SEC
            audio[k] = (audio_line(t, result) if result is not None
                        else {"kind": "audio", "t": t, "status": "invalid_audio"})
            if progress:
                progress(k, total)

    # Kareler: sırayla çözülür; k. saniyede ekranda olan kare.
    wanted: dict[int, list[int]] = {}
    for k in range(1, n + 1):
        wanted.setdefault(index.pts[index.frame_at(k * FRAME_INTERVAL_SEC)], []).append(k)
    frames: dict[int, dict] = {}
    with av.open(str(video)) as container:
        stream = container.streams.video[0]
        for frame in container.decode(stream):
            ks = wanted.get(frame.pts)
            if not ks:
                continue
            rgb = frame.to_ndarray(format="rgb24")
            result = measure_frame(models, jpeg_bytes(rgb), frame_th)
            for k in ks:
                t = k * FRAME_INTERVAL_SEC
                frames[k] = (frame_line(t, result) if result is not None
                             else {"kind": "frame", "t": t, "status": "invalid_image"})
                if progress:
                    progress(len(audio) + len(frames), total)
            if len(frames) == n:
                break
    missing = [k for k in range(1, n + 1) if k not in frames]
    if missing:
        raise EOFError(f"{video.name}: {len(missing)} kare çözülemedi (ör. {missing[0]}. sn)")

    lines = []
    for k in range(1, n + 1):
        if k in audio:
            lines.append(audio[k])
        lines.append(frames[k])
    return SessionMeasurement(float(n * FRAME_INTERVAL_SEC), lines)


def write_measurement(path: Path, head: dict, lines: list[dict]) -> None:
    """Önce .tmp, sonra yerine: yarıda kesilen ölçüm tamamlanmış görünmesin."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(obj, ensure_ascii=False) + "\n"
                     for obj in (head, *lines, {"kind": "end", "lines": len(lines)}))
    os.replace(tmp, path)


def measure_session(models, video: Path, session_id: str, fp: dict, frame_th, audio_th,
                    progress: Progress | None = None) -> Path:
    path = measurement_path(video, session_id)
    m = measure_video(models, video, frame_th, audio_th, progress)
    write_measurement(path, header(session_id, m.duration_sec, video, fp), m.lines)
    return path
