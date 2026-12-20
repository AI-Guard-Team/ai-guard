"""Deney 2 etiketleme aracı (D7, E7): videodan olay başlangıç ve bitişlerini işaretleyip etiket CSV'si yazar.

    cd vision
    .venv\\Scripts\\python -m deney2.label_session E:\\deney2\\P07_senaryolu_A.mkv --rater 1
    .venv\\Scripts\\python -m deney2.label_session E:\\deney2\\P01_senaryolu_A.mkv --rater 1 --out E:\\deney2\\ayar\\K2

- Girdi: <session_id>.mkv ve varsa yanındaki <session_id>_zaman.csv (kayıt aracının taslağı).
- Çıktı: <session_id>_etiket_1.csv ya da _etiket_2.csv (--rater) ve <session_id>_etiket_<n>_notlar.txt; --out
  verilmezse videonun klasörüne. Repo içine yazmaz. Dosya varsa açılışta okunur ve düzenlenir.
- Kaydederken compare_labels.read_labels ile doğrulanır (yönergedeki CSV kuralları; ayrı kural yazılmadı).
- Senaryolu oturumda taslaktaki olaylar sırayla gezilir (her olayın 3 sn öncesine atlanır); taslağın zamanı etikete
  aktarılmaz, etiket videodan çıkarılır. Videoda olmayan olay X ile geçilir ve notlara yazılır.
- Görüntü PyAV ile kare kare (anahtar kareden ileri çözülerek doğru kare), ses sounddevice ile çalınır; ses
  çalınamazsa araç sessiz açılır, enerji şeridi yine gösterilir.

Yönerge: docs/deney2/etiketleme-yonergesi.md. Kararlar: MIMARI-KARARLAR K-57, K-59.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import io
import os
import re
import sys
import time
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path

import numpy as np

from deney2 import scenario
from deney2.compare_labels import (
    HEADER,
    SESSION_RE,
    Label,
    LabelError,
    overlaps,
    read_labels,
)
from deney2.record_session import REPO_ROOT, UsageError, validate_output_dir

EVENT_TYPES = scenario.EVENT_TYPES   # 1–6 tuşlarının sırası
NAV_LEAD_SEC = 3.0                   # olaya atlarken bu kadar önceden başla
STEP_SMALL_SEC = 0.1
STEP_BIG_SEC = 1.0
ENERGY_WINDOW_SEC = 0.02
ENERGY_FLOOR_DB = -60.0
VIDEO_SIZE = (640, 480)

# Etiketleme yönergesindeki tanımların kısa hâli (ekranda gösterilir).
DEFINITIONS = {
    "FACE_MISSING": (("Yüzün kadrajdan çıktığı ilk kare: gözler ve burun kadraj dışında ya da tamamen kapalı. "
                      "Baş çevrildiği için yandan görünmesi bu değil (GAZE_AWAY)."),
                     "Yüzün yeniden kadraja girdiği ilk kare (iki göz ve burun görünür)."),
    "MULTIPLE_FACES": ("İkinci gerçek kişinin yüzünün (iki göz ve burun) kadrajda göründüğü ilk kare.",
                       "O yüzün artık görünmediği ilk kare. Fotoğraf, poster, ekrandaki yüz etiketlenmez."),
    "GAZE_AWAY": (("Başın belirgin döndüğü ilk kare: yana ~30°'den, aşağı/yukarı ~20°'den fazla. Yalnızca "
                   "gözlerin kayması etiketlenmez."),
                  "Başın yeniden ekrana döndüğü ilk kare."),
    "PHONE": ("Telefonun (ön ya da arka yüzü) kadrajda göründüğü ilk kare.",
              "Telefonun kadrajdan çıktığı ya da masanın altına indiği ilk kare."),
    "SPEECH": ("Sesli (normal) konuşmanın ilk hecesinin duyulduğu an.",
               "Son hecenin bittiği an. 2 sn'den kısa duraklama aynı satırda, daha uzunu yeni satır."),
    "SPEECH_WHISPER": ("Fısıltının ilk hecesi.",
                       "Son hecesi. Sesli konuşmaya dönen kısım ayrı SPEECH satırı."),
}


def fmt_time(sec: float) -> str:
    m, s = divmod(max(sec, 0.0), 60)
    return f"{int(m):02d}:{s:05.2f}"


# ---------------------------------------------------------------------------
# Dosyalar
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SessionFiles:
    session_id: str
    rater: int
    video: Path
    draft: Path
    labels: Path
    notes: Path


def session_files(video: Path, rater: int, out: Path | None = None, repo_root: Path = REPO_ROOT) -> SessionFiles:
    """Girdi ve çıktı yolları; hata varsa UsageError (pencere açılmadan)."""
    if rater not in (1, 2):
        raise UsageError("--rater 1 ya da 2 olmalı")
    if video.suffix.lower() != ".mkv" or not SESSION_RE.fullmatch(video.stem):
        raise UsageError(f"Video adı <session_id>.mkv olmalı (ör. P07_senaryolu_A.mkv, P08_temiz.mkv): {video.name}")
    if not video.is_file():
        raise UsageError(f"Video yok: {video}")
    out_dir = validate_output_dir(out if out is not None else video.parent, repo_root)
    sid = video.stem
    return SessionFiles(sid, rater, video.resolve(), video.with_name(f"{sid}_zaman.csv"),
                        out_dir / f"{sid}_etiket_{rater}.csv", out_dir / f"{sid}_etiket_{rater}_notlar.txt")


# ---------------------------------------------------------------------------
# Etiketler
# ---------------------------------------------------------------------------

def _sort_key(lb: Label) -> tuple[float, float, int]:
    return lb.start_sec, lb.end_sec, EVENT_TYPES.index(lb.event_type)


@dataclass
class LabelDoc:
    """Düzenlenen etiketler. Zamanlar 0,01 sn'ye yuvarlanır; liste her değişiklikte başlangıca göre sıralanır."""

    session_id: str
    labels: list[Label] = field(default_factory=list)
    pending: tuple[str, float] | None = None   # S'ye basıldı, E bekleniyor: (tür, başlangıç)
    selected: int | None = None
    dirty: bool = False

    def _set(self, labels: list[Label], keep: Label | None = None) -> None:
        self.labels = sorted(labels, key=_sort_key)
        self.selected = self.labels.index(keep) if keep is not None else None
        self.dirty = True

    def select(self, index: int | None) -> None:
        self.selected = index if index is not None and 0 <= index < len(self.labels) else None

    def mark_start(self, t: float, event_type: str) -> str:
        """Seçili etiket varsa başlangıcını taşır; yoksa yeni etiket başlatır. Dönen metin ekrana yazılır."""
        t = round(t, 2)
        if self.selected is not None:
            lb = self.labels[self.selected]
            if t >= lb.end_sec:
                raise ValueError(f"Başlangıç ({fmt_time(t)}) bitişten ({fmt_time(lb.end_sec)}) önce olmalı")
            new = replace(lb, start_sec=t)
            self._set([x for i, x in enumerate(self.labels) if i != self.selected] + [new], keep=new)
            return f"{new.event_type} başlangıcı {fmt_time(t)}"
        self.pending = (event_type, t)
        return f"{event_type} başlangıcı {fmt_time(t)}; bitişte E"

    def mark_end(self, t: float) -> str:
        t = round(t, 2)
        if self.selected is not None:
            lb = self.labels[self.selected]
            if t <= lb.start_sec:
                raise ValueError(f"Bitiş ({fmt_time(t)}) başlangıçtan ({fmt_time(lb.start_sec)}) sonra olmalı")
            new = replace(lb, end_sec=t)
            self._set([x for i, x in enumerate(self.labels) if i != self.selected] + [new], keep=new)
            return f"{new.event_type} bitişi {fmt_time(t)}"
        if self.pending is None:
            raise ValueError("Önce S ile başlangıcı işaretleyin")
        event_type, start = self.pending
        if t <= start:
            raise ValueError(f"Bitiş ({fmt_time(t)}) başlangıçtan ({fmt_time(start)}) sonra olmalı")
        self.pending = None
        self._set([*self.labels, Label(event_type, start, t)])
        return f"Eklendi: {event_type} {fmt_time(start)}–{fmt_time(t)}"

    def set_pending_type(self, event_type: str) -> None:
        if self.pending is not None:
            self.pending = (event_type, self.pending[1])

    def delete_selected(self) -> str:
        if self.selected is None:
            if self.pending is not None:
                self.pending = None
                return "Yarım etiket silindi"
            raise ValueError("Silmek için listeden bir etiket seçin")
        lb = self.labels[self.selected]
        self._set([x for i, x in enumerate(self.labels) if i != self.selected])
        return f"Silindi: {lb.event_type} {fmt_time(lb.start_sec)}–{fmt_time(lb.end_sec)}"

    def to_csv_text(self) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(HEADER)
        for lb in self.labels:
            writer.writerow((self.session_id, lb.event_type, f"{lb.start_sec:.2f}", f"{lb.end_sec:.2f}"))
        return buf.getvalue()

    def save(self, path: Path) -> None:
        """Geçici dosyaya yazar, compare_labels.read_labels ile doğrular, geçerliyse yerine koyar.
        Geçersizse LabelError; var olan dosyaya dokunulmaz."""
        if self.pending is not None:
            raise LabelError("Yarım etiket var: E ile bitirin ya da Del ile silin")
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(self.to_csv_text(), encoding="utf-8", newline="")
        try:
            read_labels(tmp, self.session_id)
        except LabelError as e:
            tmp.unlink(missing_ok=True)
            raise LabelError(str(e).replace(tmp.name, path.name)) from e
        os.replace(tmp, path)
        self.dirty = False


# ---------------------------------------------------------------------------
# Taslak, gezinti ve notlar
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DraftEvent:
    number: int              # 1'den başlar
    event_type: str
    start_sec: float
    end_sec: float
    instruction: str | None  # gönüllüye gösterilen yönerge (senaryo CSV'sinden)

    @property
    def target_sec(self) -> float:
        return max(0.0, self.start_sec - NAV_LEAD_SEC)


def load_draft(path: Path, session_id: str) -> list[DraftEvent]:
    """_zaman.csv'yi okur (etiketle aynı biçim, aynı doğrulama). Yönerge metni senaryodan sıra numarasıyla eklenir."""
    if not path.exists():
        return []
    _, rows = read_labels(path, session_id)
    m = re.search(r"senaryolu_([AB])$", session_id)
    steps = scenario.load(m.group(1)) if m else []
    out = []
    for i, lb in enumerate(rows):
        instruction = steps[i].instruction if i < len(steps) and steps[i].event_type == lb.event_type else None
        out.append(DraftEvent(i + 1, lb.event_type, lb.start_sec, lb.end_sec, instruction))
    return out


def is_covered(ev: DraftEvent, labels: list[Label]) -> bool:
    """Taslak olayın karşılığı var mı: aynı türde, ±2 sn genişletilince örtüşen etiket (compare_labels kuralı)."""
    draft = Label(ev.event_type, ev.start_sec, ev.end_sec)
    return any(lb.event_type == ev.event_type and overlaps(draft, lb) for lb in labels)


@dataclass
class DraftNav:
    events: list[DraftEvent]
    current: int | None = None   # events içindeki sıra

    @property
    def event(self) -> DraftEvent | None:
        return None if self.current is None else self.events[self.current]

    def go(self, index: int) -> DraftEvent | None:
        if not self.events:
            return None
        self.current = max(0, min(index, len(self.events) - 1))
        return self.events[self.current]

    def next(self) -> DraftEvent | None:
        return self.go(0 if self.current is None else self.current + 1)

    def prev(self) -> DraftEvent | None:
        return self.go(0 if self.current is None else self.current - 1)

    def first_open(self, labels: list[Label], skipped: set[int]) -> int | None:
        """Ne etiketi ne de "olmadı" notu olan ilk olay (kaldığı yerden devam)."""
        for i, ev in enumerate(self.events):
            if ev.number not in skipped and not is_covered(ev, labels):
                return i
        return None


class NotesFile:
    """<session_id>_etiket_<n>_notlar.txt. Araç yalnızca "OLMADI" satırı ekler; elle yazılan notlara dokunmaz."""

    LINE_RE = re.compile(r"^OLMADI (?P<sid>\S+) olay (?P<n>\d+)/")

    def __init__(self, path: Path, session_id: str) -> None:
        self.path, self.session_id = path, session_id

    def skipped(self) -> set[int]:
        if not self.path.exists():
            return set()
        out = set()
        for line in self.path.read_text(encoding="utf-8-sig").splitlines():
            m = self.LINE_RE.match(line)
            if m and m.group("sid") == self.session_id:
                out.add(int(m.group("n")))
        return out

    def add_skip(self, ev: DraftEvent, total: int) -> bool:
        """Olay videoda yok; satır eklendiyse True, zaten yazılıysa False."""
        if ev.number in self.skipped():
            return False
        line = (f"OLMADI {self.session_id} olay {ev.number}/{total} {ev.event_type} "
                f"(taslak {ev.start_sec:.2f}-{ev.end_sec:.2f} sn): videoda yok, etiketlenmedi\n")
        with self.path.open("a", encoding="utf-8", newline="") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        return True


@dataclass
class Session:
    files: SessionFiles
    doc: LabelDoc
    nav: DraftNav
    notes: NotesFile

    @property
    def scripted(self) -> bool:
        return bool(self.nav.events)

    def resume_sec(self) -> float:
        """Açılışta imlecin yeri: ilk açık taslak olayın 3 sn öncesi; temiz oturumda son etiketin bitişi."""
        if self.scripted:
            index = self.nav.first_open(self.doc.labels, self.notes.skipped())
            if index is None:   # hepsi etiketli ya da geçilmiş: baştan, gözden geçirmek için
                self.nav.go(0)
                return 0.0
            return self.nav.go(index).target_sec
        return max((lb.end_sec for lb in self.doc.labels), default=0.0)


def open_session(files: SessionFiles) -> Session:
    """Var olan etiket dosyasını, taslağı ve notları yükler. Etiket dosyası geçersizse LabelError (dosyaya dokunulmaz)."""
    labels: list[Label] = []
    if files.labels.exists():
        _, labels = read_labels(files.labels, files.session_id)
    doc = LabelDoc(files.session_id, sorted(labels, key=_sort_key))
    return Session(files, doc, DraftNav(load_draft(files.draft, files.session_id)),
                   NotesFile(files.notes, files.session_id))


# ---------------------------------------------------------------------------
# Görüntü: kare zamanları ve doğru kareye atlama
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FrameIndex:
    """Videonun kare zamanları (gösterim sırasında) ve anahtar kareleri; paketlerden, çözmeden çıkarılır.
    Kayıt değişken kare hızlı olduğu için zaman → kare fps × t ile değil bu listeyle bulunur."""

    pts: tuple[int, ...]
    key_pts: tuple[int, ...]
    time_base: Fraction

    @classmethod
    def build(cls, path: Path) -> FrameIndex:
        import av

        with av.open(str(path)) as container:
            if not container.streams.video:
                raise UsageError(f"{path.name}: video akışı yok")
            stream = container.streams.video[0]
            pts, keys = [], []
            for packet in container.demux(stream):
                if packet.pts is None or packet.size == 0:
                    continue
                pts.append(packet.pts)
                if packet.is_keyframe:
                    keys.append(packet.pts)
            if not pts:
                raise UsageError(f"{path.name}: kare yok")
            return cls(tuple(sorted(pts)), tuple(sorted(keys)) or (min(pts),), stream.time_base)

    def __len__(self) -> int:
        return len(self.pts)

    def time_of(self, index: int) -> float:
        return float(self.pts[index] * self.time_base)

    @property
    def times(self) -> list[float]:
        return [float(p * self.time_base) for p in self.pts]

    def frame_at(self, t: float) -> int:
        """t anında ekranda olan kare: zamanı ≤ t olan son kare (ilk kareden önce ilk kare)."""
        target = t / self.time_base + Fraction(1, 1000)   # yuvarlama payı
        return max(0, bisect.bisect_right(self.pts, target) - 1)

    def keyframe_before(self, index: int) -> int:
        """index karesinden önceki (ya da kendisi olan) anahtar karenin pts'i."""
        i = bisect.bisect_right(self.key_pts, self.pts[index]) - 1
        return self.key_pts[max(i, 0)]

    @property
    def duration(self) -> float:
        times = self.times
        step = float(np.median(np.diff(times))) if len(times) > 1 else 1 / 30
        return times[-1] + step


class FrameReader:
    """İstenen kareyi çözer. Hedef çözücünün önündeyse ve arada anahtar kare yoksa kaldığı yerden devam eder;
    değilse hedeften önceki anahtar kareye gidip ileri çözer. Son çözülen kareler önbellekte (geri adımlar için)."""

    CACHE = 90

    def __init__(self, path: Path, index: FrameIndex | None = None, size: tuple[int, int] = VIDEO_SIZE) -> None:
        import av

        self.index = index or FrameIndex.build(path)
        self.size = size
        self._container = av.open(str(path))
        self._stream = self._container.streams.video[0]
        self._decoder = None
        self._last_pts: int | None = None
        self._cache: OrderedDict[int, object] = OrderedDict()
        self.seeks = 0

    def close(self) -> None:
        self._container.close()

    def _seek(self, key_pts: int) -> None:
        self._container.seek(key_pts, stream=self._stream, backward=True, any_frame=False)
        self._decoder = self._container.decode(self._stream)
        self._last_pts = None
        self.seeks += 1

    def _remember(self, frame) -> None:
        self._cache[frame.pts] = frame
        self._cache.move_to_end(frame.pts)
        while len(self._cache) > self.CACHE:
            self._cache.popitem(last=False)

    def frame(self, index: int):
        """av.VideoFrame (zamanı index.pts[index])."""
        target = self.index.pts[index]
        if target in self._cache:
            self._cache.move_to_end(target)
            return self._cache[target]
        key = self.index.keyframe_before(index)
        last = self._last_pts
        if self._decoder is None or last is None or target <= last or key > last:
            self._seek(key)
        tried_earlier = False
        while True:
            for frame in self._decoder:
                if frame.pts is None:
                    continue
                if self._last_pts is None and frame.pts > target and not tried_earlier:
                    break   # atlama hedefin ötesine düştü; daha önceki anahtar kareden dene
                self._last_pts = frame.pts
                self._remember(frame)
                if frame.pts >= target:
                    return frame
            else:
                raise EOFError(f"Kare {index} çözülemedi (dosya sonu)")
            tried_earlier = True
            k = bisect.bisect_left(self.index.key_pts, key) - 1
            self._seek(self.index.key_pts[k] if k >= 0 else self.index.pts[0])

    def rgb(self, index: int) -> np.ndarray:
        w, h = self.size
        return self.frame(index).to_ndarray(width=w, height=h, format="rgb24")


def ppm_bytes(rgb: np.ndarray) -> bytes:
    """Tk PhotoImage'ın Pillow'suz açabildiği biçim."""
    h, w = rgb.shape[:2]
    return f"P6 {w} {h} 255\n".encode("ascii") + np.ascontiguousarray(rgb, dtype=np.uint8).tobytes()


# ---------------------------------------------------------------------------
# Ses
# ---------------------------------------------------------------------------

def _frame_to_mono(frame) -> np.ndarray:
    """PyAV ses çerçevesini [-1, 1] float32 mono'ya çevirir (s16, s32, flt, dbl; paketli ya da düzlemsel)."""
    arr = frame.to_ndarray()
    channels = len(frame.layout.channels)
    if not frame.format.is_planar:
        arr = arr.reshape(-1, channels).T
    if np.issubdtype(arr.dtype, np.integer):
        info = np.iinfo(arr.dtype)
        x = arr.astype(np.float32)
        if info.min == 0:  # u8
            x = (x - 128.0) / 128.0
        else:
            x /= float(-info.min)
    else:
        x = arr.astype(np.float32)
    return x.mean(axis=0)


@dataclass
class AudioTrack:
    """Bellekte int16 mono ses; örnek 0 = medya zamanı 0 (her çerçeve kendi zamanına konur)."""

    samples: np.ndarray
    rate: int

    @classmethod
    def load(cls, path: Path) -> AudioTrack | None:
        import av

        with av.open(str(path)) as container:
            if not container.streams.audio:
                return None
            stream = container.streams.audio[0]
            rate = stream.rate or stream.codec_context.sample_rate
            parts: list[tuple[int, np.ndarray]] = []
            cursor = 0
            for frame in container.decode(stream):
                start = round(float(frame.pts * frame.time_base) * rate) if frame.pts is not None else cursor
                mono = _frame_to_mono(frame)
                parts.append((max(start, 0), mono))
                cursor = max(start, 0) + len(mono)
        if not parts:
            return None
        total = max(s + len(x) for s, x in parts)
        out = np.zeros(total, dtype=np.float32)
        for s, x in parts:
            out[s:s + len(x)] = x
        return cls(np.clip(np.round(out * 32767), -32768, 32767).astype(np.int16), int(rate))

    @property
    def duration(self) -> float:
        return len(self.samples) / self.rate

    def energy_db(self, window_sec: float = ENERGY_WINDOW_SEC) -> np.ndarray:
        """window_sec'lik dilimlerin RMS düzeyi (dBFS), ENERGY_FLOOR_DB..0 aralığında."""
        n = max(1, round(self.rate * window_sec))
        k = len(self.samples) // n
        if k == 0:
            return np.full(0, ENERGY_FLOOR_DB, dtype=np.float32)
        x = self.samples[:k * n].astype(np.float32).reshape(k, n) / 32768.0
        rms = np.sqrt(np.mean(x * x, axis=1))
        db = 20 * np.log10(np.maximum(rms, 1e-9))
        return np.clip(db, ENERGY_FLOOR_DB, 0.0).astype(np.float32)


class AudioPlayer:
    """sounddevice ile çalma. Saat: çalınan örnek sayısı, çıkış gecikmesi düşülerek."""

    def __init__(self, track: AudioTrack) -> None:
        import sounddevice as sd

        self.track = track
        self._pos = 0
        self._ref: tuple[float, float] | None = None   # (medya zamanı, o örneğin hoparlöre ulaşacağı an)
        self._stream = sd.OutputStream(samplerate=track.rate, channels=1, dtype="int16", callback=self._callback)

    def _callback(self, outdata, frames, _time_info, _status) -> None:
        start = self._pos
        chunk = self.track.samples[start:start + frames]
        outdata[:len(chunk), 0] = chunk
        outdata[len(chunk):, 0] = 0
        self._pos = start + frames
        self._ref = (start / self.track.rate, time.perf_counter() + float(self._stream.latency))

    def play(self, t: float) -> None:
        self._pos = max(0, round(t * self.track.rate))
        self._ref = None
        self._stream.start()

    def stop(self) -> None:
        if self._stream.active:
            self._stream.abort()

    def clock(self) -> float | None:
        ref = self._ref
        if ref is None:
            return None
        media, wall = ref
        return media + max(0.0, time.perf_counter() - wall)

    def close(self) -> None:
        self.stop()
        self._stream.close()


# ---------------------------------------------------------------------------
# Arayüz (tkinter)
# ---------------------------------------------------------------------------

HELP_TEXT = ("Boşluk oynat/durdur · ← → 0,1 sn · Shift+← → 1 sn\n"
             "S başlangıç · E bitiş · N sonraki olay · P önceki olay · X olay olmadı\n"
             "1–6 tür: " + "  ".join(f"{i} {t}" for i, t in enumerate(scenario.EVENT_TYPES, start=1)) + "\n"
             "Del seçili etiketi sil · Esc seçimi kaldır · Ctrl+S kaydet\n"
             "Listede tıklanan etiket seçilir; seçiliyken S/E onun sınırını imlece taşır")
TYPE_COLORS = {"FACE_MISSING": "#E5534B", "MULTIPLE_FACES": "#C69026", "GAZE_AWAY": "#57AB5A", "PHONE": "#539BF5",
               "SPEECH": "#B083F0", "SPEECH_WHISPER": "#E275AD"}
BG, PANEL, FG, MUTED, ERR, OK = "#14171C", "#1B2027", "#E6EDF3", "#8B949E", "#F47067", "#8DDB8C"
STRIP_W, ZOOM_H, OVERVIEW_H, ZOOM_SEC = 1100, 80, 36, 10.0


class TkApp:
    def __init__(self, session: Session, reader: FrameReader, audio: AudioTrack | None,
                 player: AudioPlayer | None, audio_note: str) -> None:
        import tkinter as tk
        from tkinter import font as tkfont

        self.tk = tk
        self.s, self.reader, self.audio, self.player = session, reader, audio, player
        self.doc = session.doc
        self.index = reader.index
        self.duration = max(self.index.duration, audio.duration if audio else 0.0)
        self.energy = audio.energy_db() if audio else None
        self.cursor = 0.0
        self.playing = False
        self._play_ref = (0.0, 0.0)
        self._shown_frame = -1
        self._photo = None
        self.current_type = EVENT_TYPES[0]

        root = self.root = tk.Tk()
        root.title(f"Deney 2 etiketleme · {session.files.session_id} · {session.files.rater}. etiketleyen")
        root.configure(bg=BG)
        family = tkfont.nametofont("TkDefaultFont").actual()["family"]
        self.f_text, self.f_bold, self.f_big = (family, 11), (family, 11, "bold"), (family, 15, "bold")

        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=10, pady=(10, 4))
        self.video = tk.Label(top, bg="black", width=VIDEO_SIZE[0], height=VIDEO_SIZE[1])
        self.video.pack(side="left")
        side = tk.Frame(top, bg=PANEL, width=STRIP_W - VIDEO_SIZE[0] - 10, height=VIDEO_SIZE[1])
        side.pack(side="left", fill="both", expand=True, padx=(10, 0))
        side.pack_propagate(False)
        wrap = STRIP_W - VIDEO_SIZE[0] - 40
        self.ev_title = self._label(side, "", self.f_big)
        self.ev_title.pack(anchor="w", padx=10, pady=(8, 2))
        self.ev_body = self._label(side, "", self.f_text, wraplength=wrap)
        self.ev_body.pack(anchor="w", padx=10)
        self.type_label = self._label(side, "", self.f_bold)
        self.type_label.pack(anchor="w", padx=10, pady=(8, 2))
        self._label(side, "Etiketler (tıkla: seç ve atla)", self.f_text, MUTED).pack(anchor="w", padx=10)
        box = tk.Frame(side, bg=PANEL)
        box.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        self.listbox = tk.Listbox(box, font=("Courier New", 10), bg=BG, fg=FG, selectbackground="#2F81F7",
                                  activestyle="none", takefocus=0, exportselection=False, highlightthickness=0)
        scroll = tk.Scrollbar(box, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", self._on_list_select)
        self._label(side, HELP_TEXT, (family, 9), MUTED, wraplength=wrap).pack(side="bottom", anchor="w", padx=10,
                                                                              pady=(0, 8), before=box)

        self.status = self._label(root, "", self.f_bold)
        self.status.pack(anchor="w", padx=10)
        self.message = self._label(root, "", self.f_text, OK)
        self.message.pack(anchor="w", padx=10)
        self.zoom = tk.Canvas(root, width=STRIP_W, height=ZOOM_H, bg=PANEL, highlightthickness=0)
        self.zoom.pack(padx=10, pady=(4, 2))
        self.overview = tk.Canvas(root, width=STRIP_W, height=OVERVIEW_H, bg=PANEL, highlightthickness=0)
        self.overview.pack(padx=10, pady=(2, 10))
        root.geometry("+0+0")
        self.audio_note = audio_note

        self._bind_keys()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._draw_overview_static()
        self.cursor = min(session.resume_sec(), self.duration)
        if session.nav.event is not None:
            self.current_type = session.nav.event.event_type
        self._refresh_all()
        self._say(self._open_message())

    # ----- yardımcılar -----
    def _label(self, parent, text, font, color=FG, **kw):
        return self.tk.Label(parent, text=text, font=font, fg=color, bg=parent["bg"], justify="left", anchor="w", **kw)

    def _say(self, text: str, error: bool = False) -> None:
        self.message.configure(text=text, fg=ERR if error else OK)

    def _open_message(self) -> str:
        parts = []
        if self.s.files.labels.exists():
            parts.append(f"{self.s.files.labels.name} açıldı ({len(self.doc.labels)} etiket), kaldığınız yerden devam")
        if self.s.scripted and self.s.nav.first_open(self.doc.labels, self.s.notes.skipped()) is None \
                and (self.doc.labels or self.s.notes.skipped()):
            parts.append("bütün taslak olaylar etiketli ya da geçilmiş")
        parts.append(self.audio_note)
        return " · ".join(parts)

    def _bind_keys(self) -> None:
        r = self.root
        binds = {
            "<space>": self._toggle_play,
            "<Left>": lambda e: self._step(-STEP_SMALL_SEC), "<Right>": lambda e: self._step(STEP_SMALL_SEC),
            "<Shift-Left>": lambda e: self._step(-STEP_BIG_SEC), "<Shift-Right>": lambda e: self._step(STEP_BIG_SEC),
            "<Delete>": self._delete, "<Escape>": self._deselect,
            "<Control-s>": self._save, "<Control-S>": self._save,
        }
        for key, fn in (("s", self._mark_start), ("e", self._mark_end), ("n", self._next), ("p", self._prev),
                        ("x", self._skip)):
            binds[key] = fn
            binds[key.upper()] = fn
        for i, t in enumerate(EVENT_TYPES, start=1):
            binds[str(i)] = lambda e, t=t: self._choose_type(t)
        for key, fn in binds.items():
            r.bind(key, lambda e, fn=fn: (fn(e), "break")[1])

    # ----- zaman -----
    def _now(self) -> float:
        if not self.playing:
            return self.cursor
        if self.player is not None:
            t = self.player.clock()
            return self._play_ref[0] if t is None else t
        start_media, start_wall = self._play_ref
        return start_media + time.perf_counter() - start_wall

    def _seek(self, t: float) -> None:
        was_playing = self.playing
        if was_playing:
            self._pause()
        self.cursor = min(max(0.0, t), self.duration - 1e-3)
        if was_playing:
            self._play()
        self._refresh_all()

    def _play(self) -> None:
        self.playing = True
        self._play_ref = (self.cursor, time.perf_counter())
        if self.player is not None:
            try:
                self.player.play(self.cursor)
            except Exception as e:  # noqa: BLE001 - ses aygıtı sorunu aracı durdurmasın
                self.player = None
                self.audio_note = f"ses çalınamıyor ({e}); sessiz devam"
                self._say(self.audio_note, error=True)
        self.root.after(15, self._tick)

    def _pause(self) -> None:
        self.cursor = self._now()
        self.playing = False
        if self.player is not None:
            self.player.stop()

    def _tick(self) -> None:
        if not self.playing:
            return
        t = self._now()
        if t >= self.duration - 1e-3:
            self.cursor = self.duration - 1e-3
            self._pause()
        else:
            self.cursor = max(self.cursor, t)
        self._refresh_view()
        if self.playing:
            self.root.after(15, self._tick)

    # ----- tuşlar -----
    def _toggle_play(self, _e=None) -> None:
        if self.playing:
            self._pause()
            self._refresh_all()
        else:
            self._play()

    def _step(self, delta: float) -> None:
        self._seek((self._now() if self.playing else self.cursor) + delta)

    def _frame_time(self) -> float:
        """Ekrandaki karenin zamanı: S ve E bunu yazar (videoda görülen kare)."""
        return self.index.time_of(self.index.frame_at(self.cursor))

    def _edit(self, fn) -> None:
        if self.playing:
            self._pause()
        try:
            self._say(fn())
        except ValueError as e:
            self._say(str(e), error=True)
        self._refresh_all()

    def _mark_start(self, _e=None) -> None:
        self._edit(lambda: self.doc.mark_start(self._frame_time(), self.current_type))

    def _mark_end(self, _e=None) -> None:
        self._edit(lambda: self.doc.mark_end(self._frame_time()))

    def _delete(self, _e=None) -> None:
        self._edit(self.doc.delete_selected)

    def _deselect(self, _e=None) -> None:
        self.doc.select(None)
        self.listbox.selection_clear(0, "end")
        self._say("Seçim kaldırıldı; S yeni etiket başlatır")
        self._refresh_all()

    def _choose_type(self, event_type: str) -> None:
        self.current_type = event_type
        self.doc.set_pending_type(event_type)
        self._refresh_all()

    def _goto_event(self, ev: DraftEvent | None) -> None:
        if ev is None:
            self._say("Taslakta olay yok (temiz oturum): videoyu baştan sona izleyin", error=True)
            return
        self.current_type = ev.event_type
        self.doc.select(None)
        self.listbox.selection_clear(0, "end")
        self._say(f"Olay {ev.number}: taslağın 3 sn öncesi; başlangıcı ve bitişi videoda bulun")
        self._seek(ev.target_sec)

    def _next(self, _e=None) -> None:
        self._goto_event(self.s.nav.next())

    def _prev(self, _e=None) -> None:
        self._goto_event(self.s.nav.prev())

    def _skip(self, _e=None) -> None:
        ev = self.s.nav.event
        if ev is None:
            self._say("Geçilecek taslak olay yok", error=True)
            return
        if is_covered(ev, self.doc.labels):
            self._say(f"Olay {ev.number} için etiket var; olmadıysa önce etiketi silin", error=True)
            return
        added = self.s.notes.add_skip(ev, len(self.s.nav.events))
        self._say(f"Olay {ev.number} notlara yazıldı: videoda yok" if added else f"Olay {ev.number} zaten notlarda")
        if self.s.nav.current is not None and self.s.nav.current < len(self.s.nav.events) - 1:
            self._goto_event(self.s.nav.next())
        else:
            self._refresh_all()

    def _save(self, _e=None) -> bool:
        if self.playing:
            self._pause()
        try:
            self.doc.save(self.s.files.labels)
        except (LabelError, OSError) as e:
            self._say(f"Kaydedilmedi: {e}", error=True)
            self._refresh_all()
            return False
        self._say(f"Kaydedildi: {self.s.files.labels.name} ({len(self.doc.labels)} etiket)")
        self._refresh_all()
        return True

    def _on_list_select(self, _e=None) -> None:
        sel = self.listbox.curselection()
        self.root.focus_set()
        if not sel:
            return
        self.doc.select(sel[0])
        lb = self.doc.labels[sel[0]]
        self._say(f"Seçili: {lb.event_type} {fmt_time(lb.start_sec)}–{fmt_time(lb.end_sec)}; S/E sınırı taşır, "
                  "Del siler, Esc bırakır")
        self._seek(lb.start_sec)

    def _on_close(self) -> None:
        from tkinter import messagebox

        if self.doc.dirty or self.doc.pending is not None:
            answer = messagebox.askyesnocancel("Kaydedilmedi", "Kaydedilmemiş değişiklik var. Kaydedilsin mi?")
            if answer is None or (answer and not self._save()):
                return
        self.playing = False
        if self.player is not None:
            self.player.close()
        self.root.destroy()

    # ----- çizim -----
    def _refresh_all(self) -> None:
        self._refresh_panel()
        self._refresh_list()
        self._draw_overview_dynamic()
        self._refresh_view()

    def _refresh_view(self) -> None:
        t = self._now() if self.playing else self.cursor
        idx = self.index.frame_at(t)
        if idx != self._shown_frame:
            try:
                self._photo = self.tk.PhotoImage(data=ppm_bytes(self.reader.rgb(idx)), format="PPM")
                self.video.configure(image=self._photo)
                self._shown_frame = idx
            except EOFError as e:
                self._say(str(e), error=True)
        state = "▶ oynuyor" if self.playing else "❚❚ durdu"
        dirty = " · kaydedilmedi *" if self.doc.dirty or self.doc.pending else ""
        self.status.configure(text=f"{fmt_time(t)} / {fmt_time(self.duration)}   {state}   kare {idx + 1}/"
                                   f"{len(self.index)}{dirty}")
        self._draw_zoom(t)
        self.overview.coords("cursor", *self._ov_x(t), 0, *self._ov_x(t), OVERVIEW_H)

    def _refresh_panel(self) -> None:
        ev = self.s.nav.event
        if not self.s.scripted:
            self.ev_title.configure(text="Temiz oturum")
            self.ev_body.configure(text="Taslak yok. Videoyu baştan sona izleyin; bir olay görürseniz türünü 1–6 ile "
                                        "seçip S ve E ile ekleyin. Olay yoksa yalnızca Ctrl+S (dosya başlıkla yazılır).")
        elif ev is None:
            self.ev_title.configure(text="Senaryolu oturum")
            self.ev_body.configure(text="N ile ilk olaya gidin.")
        else:
            skipped = ev.number in self.s.notes.skipped()
            state = ("etiketli" if is_covered(ev, self.doc.labels) else "olmadı (notlarda)" if skipped
                     else "etiketlenmedi")
            start_def, end_def = DEFINITIONS[ev.event_type]
            lines = [f"Taslak (yalnızca yeri bulmak için): {fmt_time(ev.start_sec)}–{fmt_time(ev.end_sec)}",
                     f"Durum: {state}"]
            if ev.instruction:
                lines.append(f"Gönüllüye: {ev.instruction}")
            lines += [f"Başlangıç: {start_def}", f"Bitiş: {end_def}"]
            self.ev_title.configure(text=f"Olay {ev.number}/{len(self.s.nav.events)} · {ev.event_type}")
            self.ev_body.configure(text="\n".join(lines))
        pending = ""
        if self.doc.pending is not None:
            pending = f"   (yarım: {self.doc.pending[0]} {fmt_time(self.doc.pending[1])} – E bekleniyor)"
        n = EVENT_TYPES.index(self.current_type) + 1
        self.type_label.configure(text=f"Yeni etiket türü: [{n}] {self.current_type}{pending}",
                                  fg=TYPE_COLORS[self.current_type])

    def _refresh_list(self) -> None:
        lb_widget = self.listbox
        lb_widget.delete(0, "end")
        for lb in self.doc.labels:
            lb_widget.insert("end", f"{fmt_time(lb.start_sec)}–{fmt_time(lb.end_sec)}  {lb.event_type}")
        if self.doc.selected is not None:
            lb_widget.selection_set(self.doc.selected)
            lb_widget.see(self.doc.selected)

    def _ov_x(self, t: float) -> tuple[float]:
        return (t / self.duration * STRIP_W,)

    def _envelope_points(self, t0: float, t1: float, height: int) -> list[float]:
        """Enerji şeridi: dB düzeyi ortadan simetrik çokgen."""
        if self.energy is None or len(self.energy) == 0:
            return []
        n = len(self.energy)
        xs = np.arange(STRIP_W)
        times = t0 + (xs + 0.5) / STRIP_W * (t1 - t0)
        idx = np.clip((times / ENERGY_WINDOW_SEC).astype(int), 0, n - 1)
        level = (self.energy[idx] - ENERGY_FLOOR_DB) / -ENERGY_FLOOR_DB
        level[(times < 0) | (times >= n * ENERGY_WINDOW_SEC)] = 0
        half = height / 2
        top = half - level * (half - 2)
        bottom = half + level * (half - 2)
        pts = np.concatenate([np.stack([xs, top], 1), np.stack([xs[::-1], bottom[::-1]], 1)])
        return pts.ravel().tolist()

    def _draw_overview_static(self) -> None:
        c = self.overview
        pts = self._envelope_points(0, self.duration, OVERVIEW_H)
        if pts:
            c.create_polygon(*pts, fill="#3D4450", outline="")
        else:
            c.create_text(STRIP_W / 2, OVERVIEW_H / 2, text="ses yok", fill=MUTED)
        for ev in self.s.nav.events:
            x = ev.start_sec / self.duration * STRIP_W
            c.create_line(x, 0, x, 8, fill=TYPE_COLORS[ev.event_type], width=2)
        c.create_line(0, 0, 0, OVERVIEW_H, fill="#FFFFFF", width=2, tags="cursor")

    def _draw_overview_dynamic(self) -> None:
        c = self.overview
        c.delete("label")
        for lb in self.doc.labels:
            x0, x1 = (lb.start_sec / self.duration * STRIP_W, lb.end_sec / self.duration * STRIP_W)
            c.create_rectangle(x0, OVERVIEW_H - 8, max(x1, x0 + 2), OVERVIEW_H, fill=TYPE_COLORS[lb.event_type],
                               outline="", tags="label")
        c.tag_raise("cursor")

    def _draw_zoom(self, t: float) -> None:
        c = self.zoom
        c.delete("all")
        t0, t1 = t - ZOOM_SEC / 2, t + ZOOM_SEC / 2

        def x(sec: float) -> float:
            return (sec - t0) / (t1 - t0) * STRIP_W

        for k in range(int(np.floor(t0)), int(np.ceil(t1)) + 1):
            if k >= 0:
                c.create_line(x(k), ZOOM_H - 6, x(k), ZOOM_H, fill=MUTED)
                c.create_text(x(k) + 2, ZOOM_H - 8, text=fmt_time(k)[:5], fill=MUTED, anchor="sw",
                              font=("Courier New", 8))
        for i, lb in enumerate(self.doc.labels):
            if lb.end_sec >= t0 and lb.start_sec <= t1:
                width = 3 if i == self.doc.selected else 0
                c.create_rectangle(x(lb.start_sec), 2, x(lb.end_sec), 14, fill=TYPE_COLORS[lb.event_type],
                                   outline="#FFFFFF" if width else "", width=width)
                c.create_text(x(max(lb.start_sec, t0)) + 3, 8, text=lb.event_type, anchor="w", fill="#000000",
                              font=("Courier New", 8))
        ev = self.s.nav.event
        if ev is not None and ev.end_sec >= t0 and ev.start_sec <= t1:
            c.create_rectangle(x(ev.start_sec), 16, x(ev.end_sec), 20, fill=MUTED, outline="")
        pts = self._envelope_points(t0, t1, ZOOM_H - 14)
        if pts:
            c.create_polygon(*pts, fill="#56B6C2", outline="")
        else:
            c.create_text(STRIP_W / 2, ZOOM_H / 2, text="ses yok", fill=MUTED)
        if self.doc.pending is not None:
            px = x(self.doc.pending[1])
            c.create_line(px, 0, px, ZOOM_H, fill=TYPE_COLORS[self.doc.pending[0]], width=2, dash=(4, 2))
        c.create_line(STRIP_W / 2, 0, STRIP_W / 2, ZOOM_H, fill="#FFFFFF", width=2)

    def run(self) -> None:
        self.root.focus_force()
        self.root.mainloop()


# ---------------------------------------------------------------------------
# Komut satırı
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m deney2.label_session", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="<session_id>.mkv (şifreli diskte)")
    parser.add_argument("--rater", type=int, choices=(1, 2), required=True,
                        help="1: birinci etiketleyen (kayıtçı), 2: ikinci etiketleyen")
    parser.add_argument("--out", type=Path, help="etiket klasörü (verilmezse videonun klasörü; repo dışında olmalı)")
    return parser


def load_audio(video: Path) -> tuple[AudioTrack | None, AudioPlayer | None, str]:
    """Ses ve çalar; sorun olursa araç sessiz açılsın diye None ve açıklama döner."""
    try:
        track = AudioTrack.load(video)
    except Exception as e:  # noqa: BLE001
        return None, None, f"ses okunamadı ({e})"
    if track is None:
        return None, None, "videoda ses yok"
    try:
        player = AudioPlayer(track)
    except Exception as e:  # noqa: BLE001 - sounddevice ya da ses aygıtı yok
        return track, None, f"ses çalınamıyor ({e}); enerji şeridi gösteriliyor"
    return track, player, f"ses: {track.rate} Hz"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        files = session_files(args.video, args.rater, args.out)
        session = open_session(files)
        if not session.scripted and "senaryolu" in files.session_id:
            print(f"UYARI: {files.draft.name} yok; olaylar taslaksız, videodan bulunacak")
        reader = FrameReader(files.video)
    except (UsageError, LabelError, ValueError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 2
    audio, player, note = load_audio(files.video)
    print(f"{files.session_id}: {len(reader.index)} kare, {note}; çıktı {files.labels}")
    try:
        TkApp(session, reader, audio, player, note).run()
    finally:
        reader.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
