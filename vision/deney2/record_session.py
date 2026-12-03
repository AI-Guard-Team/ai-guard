"""Deney 2 kayıt aracı (D3): kamera ve mikrofon tek dosyada, senaryo yönergeleri ekranda, zaman çizelgesi CSV'si.

    cd vision
    .venv\\Scripts\\python -m deney2.record_session --list-devices
    .venv\\Scripts\\python -m deney2.record_session --session deneme --out E:\\deney2
    .venv\\Scripts\\python -m deney2.record_session --participant P07 --scenario A --session senaryolu --out E:\\deney2
    .venv\\Scripts\\python -m deney2.record_session --participant P07 --session temiz --out E:\\deney2

Oturumlar: senaryolu (420 sn, senaryo_A/B.csv yönergeleri), temiz (300 sn, olay yok), deneme (30 sn, rıza yok,
kimlik P00; 5. ve 25. saniyede el çırpılır, sonra check_recording ile kontrol edilir).

- Kimlik P01–P99 biçiminde; ad kabul edilmez. Tek kimlik senaryo A, çift kimlik senaryo B (zorunlu).
- --out zorunlu, var olan bir klasör olmalı ve repo içinde olmamalı (şifreli diskteki klasör, protokol).
  Aynı adlı dosya varsa üzerine yazılmaz.
- Senaryolu ve temiz oturumda kamera açılmadan önce ekranda aydınlatma metni ve açık rıza istenir
  (docs/deney2/aydinlatma-ve-riza-v1.md); üç onay kutusu (okudum, açık rıza, 18 yaşını doldurdum) işaretlenmeden
  onay verilemez. Onay yoksa hiçbir şey kaydedilmez. Meta dosyasına metnin sürümü,
  sha256'sı ve onay zamanı yazılır; ad yazılmaz.
- Çıktılar: <oturum>.mkv (H.264 640x480 30 fps + PCM ses), <oturum>_zaman.csv (session_id, event_type, start_sec,
  end_sec; yönergelerin gerçek gösterim zamanları), <oturum>_meta.json.

Senkron (K-56): kamera ve mikrofon tek FFmpeg girdisi olarak açılır (Windows dshow, macOS avfoundation); iki akış aynı
aygıt saatiyle damgalanır ve damgalar korunarak yazılır. Yönerge zamanları medya zamanına, paketlerin varış anı ile
damgası arasındaki en küçük farkla çevrilir. Esc iki kez: kaydı durdur.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import json
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Protocol

from deney2 import scenario
from deney2.scenario import Event

VISION_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = VISION_DIR.parent
CONSENT_PATH = REPO_ROOT / "docs" / "deney2" / "aydinlatma-ve-riza-v1.md"
TOOL_VERSION = "1"

SESSIONS = ("senaryolu", "temiz", "deneme")
TRIAL_PARTICIPANT = "P00"
TRIAL_SEC = 30
TRIAL_PROMPTS = (
    Event(None, 5, 7, "Kameranın önünde TEK BİR KEZ el çırp, sonra ellerini indir."),
    Event(None, 25, 27, "Kameranın önünde yine TEK BİR KEZ el çırp, sonra ellerini indir."),
)

VIDEO_SIZE = (640, 480)
FPS = 30
TIMELINE_HEADER = ("session_id", "event_type", "start_sec", "end_sec")
PARTICIPANT_RE = re.compile(r"P(0[1-9]|[1-9][0-9])")
CONSENT_VERSION_RE = re.compile(r"^Sürüm:\s*(deney2-riza-v\d+)\s*$", re.MULTILINE)

EXIT_OK, EXIT_DEVICE, EXIT_USAGE, EXIT_NO_CONSENT, EXIT_ABORTED = 0, 1, 2, 3, 4

CLEAN_TEXT = (
    "Temiz oturum: sınav çözer gibi aşağıdaki soruları sessizce, zihninden cevapla.\n"
    "Konuşma, kâğıt ve telefon kullanma. Doğal davran; oturuşunu değiştirebilirsin.\n\n"
    "1. Bir üçgenin iç açılarının toplamı kaç derecedir?\n"
    "2. 15'in %20'si kaçtır?\n"
    "3. Türkiye'nin başkenti neresidir?\n"
    "4. Bir haftada kaç saat vardır?\n"
    "5. Suyun deniz seviyesinde kaynama sıcaklığı kaç derecedir?\n"
    "6. 3, 6, 12, 24 dizisinde sıradaki sayı nedir?\n"
    "7. Bir kilometre kaç metredir?\n"
    "8. Dünya'ya en yakın yıldız hangisidir?"
)
IDLE_TEXT = "Ekrana bak, sessiz kal.\nSıradaki yönerge burada görünecek."


class UsageError(Exception):
    """Parametre ya da klasör hatası; kamera açılmadan önce yakalanır."""


# ---------------------------------------------------------------------------
# Doğrulama ve yapılandırma (kamera ve ekran gerektirmez; testler buradan)
# ---------------------------------------------------------------------------

def validate_participant(value: str) -> str:
    if not PARTICIPANT_RE.fullmatch(value or ""):
        raise UsageError("Gönüllü kimliği P01–P99 biçiminde olmalı (ör. P07); verilen değer kabul edilmedi. "
                         "Ad ya da başka bilgi yazmayın.")
    return value


def expected_scenario(participant: str) -> str:
    """Dönüşümlü atama: tek kimlik A, çift kimlik B."""
    return "A" if int(participant[1:]) % 2 == 1 else "B"


def _norm(path: Path) -> str:
    return os.path.normcase(os.path.abspath(path.resolve()))


def is_inside(path: Path, root: Path) -> bool:
    p, r = _norm(path), _norm(root)
    try:
        return os.path.commonpath([p, r]) == r
    except ValueError:  # Windows'ta farklı sürücüler
        return False


def validate_output_dir(out: Path, repo_root: Path = REPO_ROOT) -> Path:
    if not out.exists() or not out.is_dir():
        raise UsageError(f"Çıktı klasörü yok: {out}. Şifreli diskteki klasörü önceden oluşturun (protokol).")
    if is_inside(out, repo_root):
        raise UsageError(f"Çıktı klasörü repo içinde: {out}. Kayıtlar repoya girmez; şifreli diskte bir klasör "
                         "verin.")
    return out.resolve()


def session_id(participant: str, session: str, order: str | None) -> str:
    if session == "senaryolu":
        return f"{participant}_senaryolu_{order}"
    return f"{participant}_{session}"


@dataclass(frozen=True)
class OutputPaths:
    video: Path
    timeline: Path
    meta: Path

    @classmethod
    def for_session(cls, out: Path, sid: str) -> OutputPaths:
        return cls(out / f"{sid}.mkv", out / f"{sid}_zaman.csv", out / f"{sid}_meta.json")

    def existing(self) -> list[Path]:
        return [p for p in (self.video, self.timeline, self.meta) if p.exists()]


@dataclass(frozen=True)
class ConsentText:
    version: str
    text: str
    sha256: str

    @property
    def display_text(self) -> str:
        """Markdown işaretleri (başlık #, kalın **) olmadan düz metin."""
        lines = [re.sub(r"^#+\s*", "", line).replace("**", "") for line in self.text.splitlines()]
        return "\n".join(lines).strip()


def load_consent(path: Path = CONSENT_PATH) -> ConsentText:
    if not path.exists():
        raise UsageError(f"Rıza metni bulunamadı: {path}")
    data = path.read_bytes()
    text = data.decode("utf-8")
    match = CONSENT_VERSION_RE.search(text)
    if not match:
        raise UsageError(f"{path.name}: 'Sürüm: deney2-riza-vN' satırı yok")
    return ConsentText(match.group(1), text, hashlib.sha256(data).hexdigest())


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


# Rıza ekranındaki onay kutuları; üçü de işaretli değilse "Onaylıyorum" etkin olmaz.
CONSENT_CHECKBOXES = (
    "Aydınlatma metnini okudum ve anladım.",
    "Video ve ses kaydımın bu metinde yazan amaçla işlenmesine açık rıza veriyorum.",
    "18 yaşını doldurdum.",
)


def consent_complete(checked: list[bool]) -> bool:
    return len(checked) == len(CONSENT_CHECKBOXES) and all(checked)


def consent_record(consent: ConsentText, accepted_at: str) -> dict:
    """Onay yalnızca üç kutu da işaretliyken verilebildiği için yaş beyanı da onayın parçası."""
    return {"textVersion": consent.version, "textSha256": consent.sha256, "acceptedAtUtc": accepted_at,
            "adultConfirmed": True}


@dataclass(frozen=True)
class SessionConfig:
    participant: str
    session: str
    order: str | None
    session_id: str
    out: Path
    paths: OutputPaths
    duration_sec: float
    events: tuple[Event, ...]
    consent: ConsentText | None
    scenario_sha256: str | None
    camera: str | None = None
    mic: str | None = None

    @property
    def needs_consent(self) -> bool:
        return self.session != "deneme"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m deney2.record_session", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--participant", help="gönüllü kimliği, P01–P99 (deneme oturumunda verilmez: P00)")
    parser.add_argument("--scenario", choices=scenario.ORDERS, help="senaryolu oturumda A ya da B (tek: A, çift: B)")
    parser.add_argument("--session", choices=SESSIONS, help="oturum türü")
    parser.add_argument("--out", type=Path, help="çıktı klasörü (zorunlu; şifreli disk, repo dışı)")
    parser.add_argument("--camera", help="kamera adı (Windows) ya da sırası (macOS); verilmezse ilk kamera")
    parser.add_argument("--mic", help="mikrofon adı (Windows) ya da sırası (macOS); verilmezse ilk mikrofon")
    parser.add_argument("--list-devices", action="store_true", help="kamera ve mikrofonları listele ve çık")
    return parser


def make_config(args: argparse.Namespace, repo_root: Path = REPO_ROOT,
                consent_path: Path = CONSENT_PATH) -> SessionConfig:
    """Bütün kontroller burada; hata varsa UsageError (kamera henüz açılmadı)."""
    if not args.session:
        raise UsageError("--session zorunlu: senaryolu, temiz ya da deneme")
    if args.out is None:
        raise UsageError("--out zorunlu: şifreli diskteki çıktı klasörü")
    if args.session == "deneme":
        if args.participant not in (None, TRIAL_PARTICIPANT):
            raise UsageError("Deneme oturumu gönüllüyle yapılmaz; kimlik P00 kullanılır (--participant vermeyin).")
        participant = TRIAL_PARTICIPANT
    else:
        if not args.participant:
            raise UsageError("--participant zorunlu (P01–P99)")
        participant = validate_participant(args.participant)

    order = None
    events: tuple[Event, ...] = ()
    scenario_sha = None
    if args.session == "senaryolu":
        if not args.scenario:
            raise UsageError(f"Senaryolu oturumda --scenario zorunlu ({participant} için "
                             f"{expected_scenario(participant)})")
        if args.scenario != expected_scenario(participant):
            raise UsageError(f"{participant} için senaryo {expected_scenario(participant)} olmalı "
                             "(tek kimlik A, çift kimlik B; protokol).")
        order = args.scenario
        try:
            events = tuple(scenario.load(order))
        except ValueError as e:
            raise UsageError(str(e)) from e
        scenario_sha = hashlib.sha256(scenario.csv_path(order).read_bytes()).hexdigest()
        duration = float(scenario.TOTAL_SEC)
    elif args.session == "temiz":
        if args.scenario:
            raise UsageError("Temiz oturumda senaryo yok; --scenario vermeyin.")
        duration = float(scenario.CLEAN_TOTAL_SEC)
    else:
        events = TRIAL_PROMPTS
        duration = float(TRIAL_SEC)

    out = validate_output_dir(args.out, repo_root)
    sid = session_id(participant, args.session, order)
    paths = OutputPaths.for_session(out, sid)
    if existing := paths.existing():
        raise UsageError("Bu oturumun dosyaları zaten var, üzerine yazılmaz: "
                         + ", ".join(p.name for p in existing))
    consent = load_consent(consent_path) if args.session != "deneme" else None
    return SessionConfig(participant, args.session, order, sid, out, paths, duration, events, consent,
                         scenario_sha, args.camera, args.mic)


# ---------------------------------------------------------------------------
# Zaman çizelgesi ve meta dosyası
# ---------------------------------------------------------------------------

class TimelineWriter:
    """Etiket biçimiyle aynı CSV (E7, D7). Her satır yazılınca diske iner; araç çökse de kalır."""

    def __init__(self, path: Path, sid: str) -> None:
        self.path, self.sid = path, sid
        with path.open("x", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerow(TIMELINE_HEADER)

    def append(self, event_type: str, start_sec: float, end_sec: float) -> None:
        with self.path.open("a", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerow((self.sid, event_type, f"{start_sec:.2f}", f"{end_sec:.2f}"))
            f.flush()
            os.fsync(f.fileno())


def write_meta(path: Path, meta: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def initial_meta(cfg: SessionConfig, consent: dict | None) -> dict:
    return {
        "tool": "deney2.record_session",
        "toolVersion": TOOL_VERSION,
        "sessionId": cfg.session_id,
        "participantId": cfg.participant,
        "session": cfg.session,
        "scenario": cfg.order,
        "scenarioSha256": cfg.scenario_sha256,
        "plannedDurationSec": cfg.duration_sec,
        "consent": consent,
        "recordingStartedAtUtc": None,
        "completed": False,
    }


# ---------------------------------------------------------------------------
# Yönerge zamanlaması (saf mantık; ekran ve kamera yok)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Display:
    phase: str          # idle | prepare | now | finished
    text: str
    countdown: float    # prepare/now: olayın başlamasına/bitmesine kalan; diğerleri: oturumun bitmesine kalan


@dataclass(frozen=True)
class Shown:
    event: Event
    start_sec: float    # "ŞİMDİ" yazısının gösterildiği medya zamanı
    end_sec: float      # "Bitti" yazısının gösterildiği medya zamanı


@dataclass
class ScheduleRunner:
    events: tuple[Event, ...]
    total_sec: float
    idle_text: str = IDLE_TEXT
    prepare_sec: float = scenario.PREPARE_SEC
    _index: int = 0
    _started_at: float | None = None
    shown: list[Shown] = field(default_factory=list)

    def tick(self, now: float) -> tuple[Display, list[Shown]]:
        """now: medya zamanı (sn). Yeni biten olayları ve ekranda gösterilecek durumu döner."""
        finished: list[Shown] = []
        while self._index < len(self.events):
            ev = self.events[self._index]
            if self._started_at is None:
                if now < ev.start_sec:
                    break
                self._started_at = now
            if now < ev.end_sec:
                break
            finished.append(Shown(ev, self._started_at, now))
            self._index += 1
            self._started_at = None
        self.shown.extend(finished)

        if now >= self.total_sec:
            return Display("finished", "Kayıt bitti. Teşekkürler!", 0.0), finished
        if self._index < len(self.events):
            ev = self.events[self._index]
            if self._started_at is not None:
                return Display("now", ev.instruction, ev.end_sec - now), finished
            if now >= ev.start_sec - self.prepare_sec:
                return Display("prepare", ev.instruction, ev.start_sec - now), finished
        return Display("idle", self.idle_text, self.total_sec - now), finished


# ---------------------------------------------------------------------------
# Kayıt: yazıcı (dosya) ve yakalayıcı (aygıt)
# ---------------------------------------------------------------------------

@dataclass
class StreamStats:
    count: int = 0
    first_sec: float | None = None
    last_sec: float | None = None
    max_gap_sec: float = 0.0

    def add(self, t: float) -> None:
        if self.last_sec is not None:
            self.max_gap_sec = max(self.max_gap_sec, t - self.last_sec)
        if self.first_sec is None:
            self.first_sec = t
        self.last_sec = t
        self.count += 1


class MediaWriter:
    """MKV: H.264 (yoksa MPEG-4) video, PCM ses. Zamanlar saniye olarak verilir ve olduğu gibi yazılır (değişken
    kare hızı korunur). Aygıttan bağımsız; testler kodda üretilen karelerle kullanır."""

    VIDEO_TB = Fraction(1, 1000)

    def __init__(self, path: Path) -> None:
        import av

        self._av = av
        self.path = path
        self._out = av.open(str(path), "w", format="matroska")
        self._video = self._audio = None
        self._last_video_pts = -1
        self._last_audio_pts = -1
        self.video_codec = None
        self.video_stats = StreamStats()
        self.audio_samples = 0
        self.audio_first_sec: float | None = None
        self.audio_end_sec: float | None = None
        self.audio_rate = None
        self.audio_layout = None
        self._audio_resampler = None

    def add_video(self, width: int, height: int, fps: int = FPS) -> None:
        codecs = self._av.codecs_available
        name = "libx264" if "libx264" in codecs else "mpeg4"
        stream = self._out.add_stream(name, rate=fps)
        stream.width, stream.height, stream.pix_fmt = width, height, "yuv420p"
        stream.codec_context.time_base = self.VIDEO_TB
        if name == "libx264":
            stream.options = {"preset": "veryfast", "crf": "20"}
        else:
            stream.bit_rate = 2_500_000
        self._video, self.video_codec = stream, name

    def add_audio(self, rate: int, layout: str) -> None:
        self._audio = self._out.add_stream("pcm_s16le", rate=rate, layout=layout)
        self.audio_rate, self.audio_layout = rate, layout

    def write_video(self, frame, t_sec: float) -> None:
        stream = self._video
        frame = frame.reformat(width=stream.width, height=stream.height, format="yuv420p")
        pts = max(round(t_sec * 1000), self._last_video_pts + 1)
        frame.pts, frame.time_base = pts, self.VIDEO_TB
        self._last_video_pts = pts
        self.video_stats.add(pts / 1000)
        for packet in stream.encode(frame):
            self._out.mux(packet)

    def write_audio(self, frame, t_sec: float) -> None:
        # macOS avfoundation pcm_f32le (flt) verir; Windows dshow s16. Çıktı her iki tarafta da pcm_s16le.
        if frame.format.name != "s16" or frame.layout.name != self.audio_layout:
            if self._audio_resampler is None:
                from av.audio.resampler import AudioResampler
                self._audio_resampler = AudioResampler(format="s16", layout=self.audio_layout,
                                                       rate=self.audio_rate)
            frames = self._audio_resampler.resample(frame)
        else:
            frames = [frame]
        for item in frames:
            self._write_s16(item, t_sec)
            t_sec += item.samples / self.audio_rate

    def _write_s16(self, frame, t_sec: float) -> None:
        rate = self.audio_rate
        pts = max(round(t_sec * rate), self._last_audio_pts + 1)
        frame.pts, frame.time_base, frame.sample_rate = pts, Fraction(1, rate), rate
        self._last_audio_pts = pts + frame.samples - 1
        if self.audio_first_sec is None:
            self.audio_first_sec = pts / rate
        self.audio_end_sec = (pts + frame.samples) / rate
        self.audio_samples += frame.samples
        for packet in self._audio.encode(frame):
            self._out.mux(packet)

    def close(self) -> None:
        for stream in (self._video, self._audio):
            if stream is not None:
                for packet in stream.encode(None):
                    self._out.mux(packet)
        self._out.close()

    def stats(self) -> dict:
        v = self.video_stats
        span = (v.last_sec - v.first_sec) if v.count > 1 else 0.0
        return {
            "video": {
                "codec": self.video_codec,
                "width": self._video.width if self._video else None,
                "height": self._video.height if self._video else None,
                "frames": v.count,
                "firstSec": v.first_sec,
                "lastSec": v.last_sec,
                "avgFps": round((v.count - 1) / span, 2) if span else None,
                "maxGapSec": round(v.max_gap_sec, 3),
            },
            "audio": {
                "codec": "pcm_s16le" if self._audio else None,
                "sampleRate": self.audio_rate,
                "layout": self.audio_layout,
                "samples": self.audio_samples,
                "firstSec": self.audio_first_sec,
                "endSec": self.audio_end_sec,
            },
        }


@dataclass(frozen=True)
class DeviceSpec:
    format: str
    url: str
    options: dict
    camera: str
    mic: str


def list_devices() -> dict[str, list[tuple[str, str]]]:
    """{'video': [(görünen ad, açılacak ad)], 'audio': [...]}. Windows'ta ASCII dışı adlarda FFmpeg'in alternatif adı
    kullanılır (konsol kod sayfası adı bozabiliyor)."""
    import av
    import av.logging

    fmt = "dshow" if sys.platform == "win32" else "avfoundation"
    av.logging.set_level(av.logging.VERBOSE)
    try:
        # Listeleme her zaman "çıkış" hatasıyla biter; aygıt adları günlükte.
        with av.logging.Capture() as logs, contextlib.suppress(Exception):
            av.open("dummy" if fmt == "dshow" else "", format=fmt, options={"list_devices": "true"})
    finally:
        av.logging.set_level(None)
    text = "".join(str(entry[2]) for entry in logs)
    return parse_device_list(text, fmt)


def parse_device_list(text: str, fmt: str) -> dict[str, list[tuple[str, str]]]:
    devices: dict[str, list[tuple[str, str]]] = {"video": [], "audio": []}
    if fmt == "dshow":
        pattern = re.compile(r'"([^"]+)" \((video|audio)\)\s*\n\s*Alternative name "([^"]+)"')
        for name, kind, alt in pattern.findall(text):
            devices[kind].append((name, name if name.isascii() and "\ufffd" not in name else alt))
    else:
        kind = None
        for line in text.splitlines():
            if "video devices" in line:
                kind = "video"
            elif "audio devices" in line:
                kind = "audio"
            elif kind and (m := re.search(r"\[(\d+)\] (.+)$", line)):
                devices[kind].append((m.group(2).strip(), m.group(1)))
    return devices


def device_spec(camera: str | None, mic: str | None) -> DeviceSpec:
    if sys.platform not in ("win32", "darwin"):
        raise UsageError("Araç yalnızca Windows ve macOS'ta çalışır.")
    if camera is None or mic is None:
        found = list_devices()
        if camera is None:
            if not found["video"]:
                raise UsageError("Kamera bulunamadı (--list-devices).")
            camera = found["video"][0][1]
        if mic is None:
            if not found["audio"]:
                raise UsageError("Mikrofon bulunamadı (--list-devices).")
            mic = found["audio"][0][1]
    size = f"{VIDEO_SIZE[0]}x{VIDEO_SIZE[1]}"
    if sys.platform == "win32":
        # rtbufsize: kodlayıcı bir an geride kalırsa kare düşmesin; audio_buffer_size (ms): küçük ses paketleri,
        # gecikme tahmini daha sık güncellensin.
        return DeviceSpec("dshow", f"video={camera}:audio={mic}",
                          {"video_size": size, "framerate": str(FPS), "rtbufsize": "200M",
                           "audio_buffer_size": "50"}, camera, mic)
    return DeviceSpec("avfoundation", f"{camera}:{mic}", {"video_size": size, "framerate": str(FPS)}, camera, mic)


class Recorder(Protocol):
    error: BaseException | None

    def start(self) -> None: ...
    def media_now(self) -> float | None: ...
    def stop(self) -> dict: ...


class DeviceRecorder:
    """Aygıttan okuyup MediaWriter'a yazan iş parçacığı. Medya zamanı 0 = iki akışın ilk paketlerinden erken olanı.
    max_sec: medya zamanı buna ulaşınca kayıt kendiliğinden biter (dosya planlanan süre kadar olur)."""

    def __init__(self, spec: DeviceSpec, writer: MediaWriter, max_sec: float,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.spec, self.writer, self.max_sec, self.clock = spec, writer, max_sec, clock
        self.error: BaseException | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="deney2-capture", daemon=True)
        self._offset: float | None = None   # min(varış − medya zamanı)
        self._lock = threading.Lock()
        self.input_info: dict = {}

    def start(self) -> None:
        self._thread.start()

    def media_now(self) -> float | None:
        with self._lock:
            return None if self._offset is None else self.clock() - self._offset

    def _note(self, arrival: float, t: float) -> None:
        with self._lock:
            delay = arrival - t
            self._offset = delay if self._offset is None else min(self._offset, delay)

    def _run(self) -> None:
        import av

        container = None
        try:
            container = av.open(self.spec.url, format=self.spec.format, options=self.spec.options)
            vin, ain = container.streams.video[0], container.streams.audio[0]
            vcc, acc = vin.codec_context, ain.codec_context
            self.input_info = {"videoCodec": vcc.name, "width": vcc.width, "height": vcc.height,
                               "pixFmt": vcc.pix_fmt, "audioCodec": acc.name, "sampleRate": acc.sample_rate,
                               "layout": acc.layout.name}
            self.writer.add_video(*VIDEO_SIZE)
            self.writer.add_audio(acc.sample_rate, acc.layout.name)
            pending: list[tuple[object, float]] = []
            first: dict[str, float] = {}
            t0 = None
            # macOS avfoundation kare hazır değilken EAGAIN (Errno 35) verir. PyAV bunu hataya çevirir;
            # Windows'ta bu ara olmaz. Bir anlık boşluk kaydı düşürmesin.
            finished = False
            while not finished and not self._stop.is_set():
                try:
                    for packet in container.demux(vin, ain):
                        if self._stop.is_set():
                            finished = True
                            break
                        if packet.pts is None:
                            continue
                        arrival = self.clock()
                        kind = packet.stream.type
                        first.setdefault(kind, float(packet.pts * packet.time_base))
                        if t0 is None:
                            pending.append((packet, arrival))
                            if len(first) < 2:
                                continue
                            t0 = min(first.values())
                            batch, pending = pending, []
                        else:
                            batch = [(packet, arrival)]
                        if float(packet.pts * packet.time_base) - t0 >= self.max_sec:
                            finished = True
                            break
                        for pkt, arr in batch:
                            t = float(pkt.pts * pkt.time_base) - t0
                            self._note(arr, t)
                            for frame in pkt.decode():
                                ft = float(frame.pts * frame.time_base) - t0 if frame.pts is not None else t
                                if pkt.stream.type == "video":
                                    self.writer.write_video(frame, max(ft, 0.0))
                                else:
                                    self.writer.write_audio(frame, max(ft, 0.0))
                    else:
                        finished = True
                except BlockingIOError:
                    # Uzun bekleyiş Mac'te ses kuyruğunu taşırıp örnek düşürüyor.
                    time.sleep(0.001)
        except BaseException as e:  # noqa: BLE001 - arayüze iletilir
            self.error = e
        finally:
            if container is not None:
                container.close()
            try:
                self.writer.close()
            except Exception as e:  # noqa: BLE001
                self.error = self.error or e

    def stop(self) -> dict:
        self._stop.set()
        self._thread.join(timeout=15)
        stats = self.writer.stats()
        stats["input"] = self.input_info
        return stats


# ---------------------------------------------------------------------------
# Akış
# ---------------------------------------------------------------------------

class UI(Protocol):
    def ask_consent(self, text: str, version: str) -> bool: ...
    def wait_start(self, cfg: SessionConfig) -> bool: ...
    def run_session(self, cfg: SessionConfig, recorder: Recorder, runner: ScheduleRunner,
                    on_shown: Callable[[Shown], None]) -> bool: ...
    def close(self) -> None: ...


def run(cfg: SessionConfig, ui: UI, make_recorder: Callable[[SessionConfig, MediaWriter], Recorder],
        make_writer: Callable[[Path], MediaWriter] = MediaWriter) -> int:
    """Rıza → başlat → kayıt. Rıza yoksa kamera açılmaz ve hiçbir dosya yazılmaz."""
    consent = None
    if cfg.needs_consent:
        assert cfg.consent is not None
        if not ui.ask_consent(cfg.consent.display_text, cfg.consent.version):
            print("Açık rıza verilmedi; kayıt yapılmadı, dosya yazılmadı.")
            return EXIT_NO_CONSENT
        consent = consent_record(cfg.consent, utc_now())
    if not ui.wait_start(cfg):
        print("Başlatılmadı; kayıt yapılmadı.")
        return EXIT_ABORTED

    meta = initial_meta(cfg, consent)
    writer = make_writer(cfg.paths.video)
    timeline = TimelineWriter(cfg.paths.timeline, cfg.session_id) if cfg.session != "deneme" else None
    meta["recordingStartedAtUtc"] = utc_now()
    write_meta(cfg.paths.meta, meta)
    recorder = make_recorder(cfg, writer)

    def on_shown(shown: Shown) -> None:
        if timeline is not None and shown.event.event_type:
            timeline.append(shown.event.event_type, shown.start_sec, shown.end_sec)

    runner = ScheduleRunner(cfg.events, cfg.duration_sec,
                            idle_text=CLEAN_TEXT if cfg.session == "temiz" else IDLE_TEXT)
    completed = ui.run_session(cfg, recorder, runner, on_shown)
    stats = recorder.stop()
    meta.update(stats)
    meta["prompts"] = [{"eventType": s.event.event_type, "plannedStartSec": s.event.start_sec,
                        "plannedEndSec": s.event.end_sec, "shownStartSec": round(s.start_sec, 3),
                        "shownEndSec": round(s.end_sec, 3)} for s in runner.shown]
    meta["completed"] = bool(completed and recorder.error is None)
    if recorder.error is not None:
        meta["error"] = f"{type(recorder.error).__name__}: {recorder.error}"
    write_meta(cfg.paths.meta, meta)
    if recorder.error is not None:
        print(f"Kayıt hatası: {meta['error']}")
        return EXIT_DEVICE
    print(f"{'Tamamlandı' if completed else 'Durduruldu'}: {cfg.paths.video}")
    return EXIT_OK if completed else EXIT_ABORTED


# ---------------------------------------------------------------------------
# Ekran (tkinter; yalnızca gerçek çalıştırmada içe aktarılır)
# ---------------------------------------------------------------------------

BG, FG, MUTED = "#111418", "#F2F2F2", "#9AA4AE"
PHASE_COLORS = {"idle": FG, "prepare": "#F5B83D", "now": "#FF5C5C", "finished": "#6FD08C"}


class TkUI:
    def __init__(self) -> None:
        import tkinter as tk
        from tkinter import font as tkfont

        self.tk = tk
        self.root = tk.Tk()
        self.root.title("AI-Guard Deney 2 kayıt")
        self.root.configure(bg=BG)
        self.root.attributes("-fullscreen", True)
        family = tkfont.nametofont("TkDefaultFont").actual()["family"]
        self.font_big = (family, 34, "bold")
        self.font_mid = (family, 20)
        self.font_text = (family, 14)
        self._frame = None
        self._escape_at = 0.0
        self._result = tk.StringVar(value="")
        self.root.bind("<Escape>", self._on_escape)
        self._escape_action: Callable[[], None] | None = None

    def _screen(self):
        if self._frame is not None:
            self._frame.destroy()
        self._frame = self.tk.Frame(self.root, bg=BG)
        self._frame.pack(fill="both", expand=True, padx=60, pady=40)
        return self._frame

    def _label(self, parent, text, font, color=FG, **kw):
        label = self.tk.Label(parent, text=text, font=font, fg=color, bg=BG, justify="left", **kw)
        return label

    def _wait(self) -> str:
        self._result.set("")
        self.root.wait_variable(self._result)
        return self._result.get()

    def _on_escape(self, _event=None) -> None:
        if self._escape_action is not None:
            self._escape_action()

    def ask_consent(self, text: str, version: str) -> bool:
        tk = self.tk
        f = self._screen()
        self._label(f, "Aydınlatma metni ve açık rıza", self.font_mid).pack(anchor="w")
        self._label(f, f"Metin sürümü: {version}", self.font_text, MUTED).pack(anchor="w", pady=(0, 10))
        box = tk.Frame(f, bg=BG)
        box.pack(fill="both", expand=True)
        body = tk.Text(box, wrap="word", font=self.font_text, bg="#1B2027", fg=FG, padx=16, pady=12,
                       relief="flat", height=20)
        scroll = tk.Scrollbar(box, command=body.yview)
        body.configure(yscrollcommand=scroll.set)
        body.insert("1.0", text)
        body.configure(state="disabled")
        scroll.pack(side="right", fill="y")
        body.pack(side="left", fill="both", expand=True)
        variables = [tk.IntVar(value=0) for _ in CONSENT_CHECKBOXES]
        ok = tk.Button(f, text="Onaylıyorum", font=self.font_mid, state="disabled",
                       command=lambda: self._result.set("yes"))

        def refresh(*_):
            ok.configure(state="normal" if consent_complete([bool(v.get()) for v in variables]) else "disabled")

        for var, label in zip(variables, CONSENT_CHECKBOXES, strict=True):
            tk.Checkbutton(f, text=label, variable=var, command=refresh, font=self.font_text, fg=FG, bg=BG,
                           selectcolor="#1B2027", activebackground=BG, activeforeground=FG,
                           anchor="w").pack(fill="x", pady=(10, 0))
        buttons = tk.Frame(f, bg=BG)
        buttons.pack(fill="x", pady=(16, 0))
        ok.pack(in_=buttons, side="left")
        tk.Button(buttons, text="Onaylamıyorum", font=self.font_mid,
                  command=lambda: self._result.set("no")).pack(side="left", padx=20)
        self._escape_action = lambda: self._result.set("no")
        return self._wait() == "yes"

    def wait_start(self, cfg: SessionConfig) -> bool:
        f = self._screen()
        title = {"senaryolu": f"Senaryolu oturum ({cfg.session_id}, 7 dk)",
                 "temiz": f"Temiz oturum ({cfg.session_id}, 5 dk)",
                 "deneme": "Deneme kaydı (30 sn)"}[cfg.session]
        body = {
            "senaryolu": "Yönergeler bu ekranda görünecek. Önce sarı 'Hazırlan' yazısı, sonra kırmızı 'ŞİMDİ' "
                         "yazısı gelir; kırmızı yazı süresince yönergeyi uygula, 'Bitti' gelince ekrana dön.\n"
                         "Yönerge yokken ekrana bak ve sessiz kal.",
            "temiz": "Bu oturumda yönerge yok. Ekrandaki soruları sınav çözer gibi sessizce, zihninden cevapla.",
            "deneme": "Kırmızı 'ŞİMDİ' yazısı gelince (5. ve 25. saniye) kameranın önünde TEK BİR KEZ el çırpın; art "
                      "arda alkış senkron ölçümünde kullanılamaz. Sonra check_recording çalıştırın.",
        }[cfg.session]
        self._label(f, title, self.font_big).pack(anchor="w", pady=(0, 20))
        self._label(f, body, self.font_mid, wraplength=self.root.winfo_screenwidth() - 160).pack(anchor="w")
        self.tk.Button(f, text="Başla", font=self.font_big,
                       command=lambda: self._result.set("start")).pack(anchor="w", pady=40)
        self._escape_action = lambda: self._result.set("cancel")
        return self._wait() == "start"

    def run_session(self, cfg: SessionConfig, recorder: Recorder, runner: ScheduleRunner,
                    on_shown: Callable[[Shown], None]) -> bool:
        f = self._screen()
        wrap = self.root.winfo_screenwidth() - 160
        phase_label = self._label(f, "", self.font_mid, MUTED)
        phase_label.pack(anchor="w")
        main = self._label(f, "Kamera açılıyor…", self.font_big, wraplength=wrap)
        main.pack(anchor="w", pady=(20, 20))
        counter = self._label(f, "", self.font_mid, MUTED)
        counter.pack(anchor="w")
        status = {"done": False, "completed": False}

        def finish(completed: bool) -> None:
            if not status["done"]:
                status["done"], status["completed"] = True, completed
                self.root.after(1500, lambda: self._result.set("done"))

        def on_escape() -> None:
            now = time.monotonic()
            if now - self._escape_at < 3:
                phase_label.configure(text="Durduruldu.")
                finish(False)
            else:
                self._escape_at = now
                phase_label.configure(text="Durdurmak için 3 sn içinde tekrar Esc'ye basın.")

        self._escape_action = on_escape
        recorder.start()

        def tick() -> None:
            if status["done"]:
                return
            if recorder.error is not None:
                main.configure(text=f"Kayıt hatası: {recorder.error}", fg=PHASE_COLORS["now"], font=self.font_mid)
                finish(False)
                return
            now = recorder.media_now()
            if now is not None:
                display, finished = runner.tick(now)
                for shown in finished:
                    on_shown(shown)
                prefix = {"prepare": "Hazırlan", "now": "ŞİMDİ", "idle": "", "finished": ""}[display.phase]
                phase_label.configure(text=prefix, fg=PHASE_COLORS[display.phase], font=self.font_big)
                main.configure(text=display.text, fg=PHASE_COLORS[display.phase],
                               font=self.font_text if cfg.session == "temiz" and display.phase == "idle"
                               else self.font_big)
                remaining = max(0, int(display.countdown + 0.999))
                total_left = max(0, int(cfg.duration_sec - now + 0.999))
                counter.configure(text=(f"{remaining} sn" if display.phase in ("prepare", "now") else "")
                                  + f"    Kalan süre: {total_left // 60}:{total_left % 60:02d}")
                if display.phase == "finished":
                    finish(True)
                    return
            self.root.after(40, tick)

        tick()
        self._wait()
        self._escape_action = None
        return status["completed"]

    def close(self) -> None:
        self.root.destroy()


def print_devices() -> int:
    found = list_devices()
    for kind, title in (("video", "Kameralar"), ("audio", "Mikrofonlar")):
        print(f"{title}:")
        for name, open_as in found[kind] or [("(bulunamadı)", "")]:
            print(f"  {name}" + (f"   → --{'camera' if kind == 'video' else 'mic'} \"{open_as}\"" if open_as else ""))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", line_buffering=True)
    args = build_parser().parse_args(argv)
    if args.list_devices:
        return print_devices()
    try:
        cfg = make_config(args)
        spec = device_spec(cfg.camera, cfg.mic)
    except UsageError as e:
        print(f"Hata: {e}")
        return EXIT_USAGE
    print(f"Oturum {cfg.session_id}: kamera '{spec.camera}', mikrofon '{spec.mic}', çıktı {cfg.out}")
    ui = TkUI()
    try:
        code = run(cfg, ui, lambda c, writer: DeviceRecorder(spec, writer, c.duration_sec))
    finally:
        ui.close()
    meta = json.loads(cfg.paths.meta.read_text(encoding="utf-8")) if cfg.paths.meta.exists() else None
    if meta and meta.get("video"):
        v, a = meta["video"], meta["audio"]
        print(f"Video {v['width']}x{v['height']} {v['codec']}, {v['frames']} kare, ortalama {v['avgFps']} fps, "
              f"en uzun kare aralığı {v['maxGapSec']} sn; ses {a['sampleRate']} Hz {a['layout']}, "
              f"{a['samples']} örnek. Kontrol: python -m deney2.check_recording \"{cfg.paths.video}\"")
    return code


if __name__ == "__main__":
    raise SystemExit(main())

