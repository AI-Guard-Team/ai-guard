"""Deney 2 analizi (D7, H2): sistemin olaylarını etiketlerle eşleştirir ve metrikleri hesaplar.

Model, video ve dosya yok; yalnızca etiket listeleriyle çalışır. Sistem olayları C# kurallarından gelir
(deney2.replay, MIMARI-KARARLAR K-61); burada kural yok.

Eşleştirme compare_labels'ın kuralıyla (K-57, docs/deney2/README.md "D7'ye notlar"): aynı tür, etiket iki yana
TOLERANCE_SEC genişletildiğinde sistem olayıyla örtüşüyorsa eşleşme; birebir, önce başlangıç ve bitiş farkı en küçük
çift. Kod kopyalanmadı, compare_labels.match_type ve overlaps kullanılıyor.

- **Bölünme** (README D7 notu 2): bir etiketle eşleşmiş SPEECH olayından sonra aynı etiketle örtüşen başka SPEECH
  olayları yanlış alarm sayılmaz; etiket bir kez yakalanmış sayılır. Ana sonuçlarda yalnızca SPEECH'e uygulanır;
  bütün türlere uygulanmış hâli duyarlılık satırı olarak raporlanır (ALL_SPLIT_TYPES).
- **Fısıltı** (iki aşama): önce sistemin SPEECH olayları SPEECH etiketleriyle, artanlar SPEECH_WHISPER etiketleriyle
  eşleştirilir; hâlâ artan SPEECH olayı yanlış alarmdır. Fısıltıyı yakalayan SPEECH olayı yanlış alarm değildir ama
  H2'nin SPEECH recall'una girmez ("normal ses düzeyi"); fısıltı ayrı satırda.
- **Recall, precision, F1** senaryolu oturumlardan; **saatlik yanlış alarm** temiz oturumlardan (README D7 notu 4).
  Temiz oturumdaki etiketli gerçek olay yanlış alarm sayılmaz.
- Oranlarda %95 Wilson (deney1.metrics.wilson, statsmodels); saatlik yanlış alarmda Poisson kesin %95 aralığı
  (Garwood, ki-kare ile): sayım bir oran değil.
- H2 (Proje Öneri Formu 1.1): FACE_MISSING, MULTIPLE_FACES, PHONE ve SPEECH'te recall > 0,85; en az 5 sn süren
  GAZE_AWAY'de recall > 0,75; temiz oturumlarda saatte 2'den az yanlış alarm. Karar nokta tahminine göre; aralık
  yanında yazılır.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from deney1.metrics import ALPHA, wilson
from deney2.compare_labels import Label, Match, match_type, overlaps
from deney2.scenario import SYSTEM_EVENT_TYPES, WHISPER

ROW_TYPES = (*SYSTEM_EVENT_TYPES, WHISPER)
MAIN_SPLIT_TYPES = frozenset({"SPEECH"})
ALL_SPLIT_TYPES = frozenset(SYSTEM_EVENT_TYPES)

H2_RECALL = {"FACE_MISSING": 0.85, "MULTIPLE_FACES": 0.85, "GAZE_AWAY": 0.75, "PHONE": 0.85, "SPEECH": 0.85}
H2_GAZE_MIN_SEC = 5.0           # H2: "en az 5 saniye süren bakış sapması"
H2_FALSE_ALARMS_PER_HOUR = 2.0  # H2: kopya içermeyen oturumlarda saatte 2'nin altında

CLEAN_RE = re.compile(r"P\d\d_temiz")


def is_clean(session_id: str) -> bool:
    return CLEAN_RE.fullmatch(session_id) is not None


def system_type_of(label_type: str) -> str:
    """Etiketin karşılığı olan sistem olay türü: fısıltı sistemde SPEECH olarak aranır."""
    return "SPEECH" if label_type == WHISPER else label_type


@dataclass
class TypeEval:
    """Bir oturumda bir türün sonucu. matched: (etiket, sistem olayı) çiftleri."""

    labels: list[Label] = field(default_factory=list)
    matched: list[Match] = field(default_factory=list)
    missed: list[Label] = field(default_factory=list)
    false_alarms: list[Label] = field(default_factory=list)
    splits: list[Label] = field(default_factory=list)


@dataclass
class SessionEval:
    session_id: str
    duration_sec: float
    by_type: dict[str, TypeEval]
    # Etiket türü → (etiketle örtüşen başka türden sistem olaylarının türleri, etiket kaçırıldı mı) listesi
    cross: list[tuple[str, frozenset[str], bool]]

    @property
    def clean(self) -> bool:
        return is_clean(self.session_id)


def evaluate_session(session_id: str, labels: list[Label], system: list[Label], duration_sec: float,
                     split_types: Iterable[str] = MAIN_SPLIT_TYPES) -> SessionEval:
    """Bir oturumun etiketlerini sistem olaylarıyla eşleştirir."""
    split_types = frozenset(split_types)
    by_type = {t: TypeEval() for t in ROW_TYPES}
    for t in SYSTEM_EVENT_TYPES:
        own = [lb for lb in labels if lb.event_type == t]
        events = [e for e in system if e.event_type == t]
        matched, missed, extra = match_type(own, events)
        by_type[t] = TypeEval(own, matched, missed)
        covered = [m.first for m in matched]

        if t == "SPEECH":
            whisper = [lb for lb in labels if lb.event_type == WHISPER]
            w_matched, w_missed, extra = match_type(whisper, extra)
            by_type[WHISPER] = TypeEval(whisper, w_matched, w_missed)
            covered += [m.first for m in w_matched]

        for e in extra:
            if t in split_types and any(overlaps(lb, e) for lb in covered):
                by_type[t].splits.append(e)
            else:
                by_type[t].false_alarms.append(e)

    cross = []
    for t in ROW_TYPES:
        missed_ids = {id(lb) for lb in by_type[t].missed}
        for lb in by_type[t].labels:
            others = frozenset(e.event_type for e in system
                               if e.event_type != system_type_of(t) and overlaps(lb, e))
            cross.append((t, others, id(lb) in missed_ids))
    return SessionEval(session_id, duration_sec, by_type, cross)


# ---------- Toplam ----------

@dataclass
class Counts:
    labels: int = 0
    tp: int = 0
    fp: int = 0
    splits: int = 0

    @property
    def fn(self) -> int:
        return self.labels - self.tp

    @property
    def recall(self) -> float | None:
        return self.tp / self.labels if self.labels else None

    @property
    def recall_ci(self) -> tuple[float, float] | None:
        return wilson(self.tp, self.labels)

    @property
    def precision(self) -> float | None:
        n = self.tp + self.fp
        return self.tp / n if n else None

    @property
    def precision_ci(self) -> tuple[float, float] | None:
        return wilson(self.tp, self.tp + self.fp)

    @property
    def f1(self) -> float | None:
        n = 2 * self.tp + self.fp + self.fn
        return 2 * self.tp / n if n else None

    def add(self, te: TypeEval, with_fp: bool = True) -> None:
        self.labels += len(te.labels)
        self.tp += len(te.matched)
        if with_fp:
            self.fp += len(te.false_alarms)
            self.splits += len(te.splits)


def poisson_ci(count: int, alpha: float = ALPHA) -> tuple[float, float]:
    """Poisson sayımı için kesin (Garwood) %(1 − α) aralığı."""
    from scipy.stats import chi2

    if count < 0:
        raise ValueError(f"Geçersiz sayım: {count}")
    low = 0.0 if count == 0 else float(chi2.ppf(alpha / 2, 2 * count)) / 2
    high = float(chi2.ppf(1 - alpha / 2, 2 * count + 2)) / 2
    return low, high


@dataclass
class AlarmRate:
    count: int
    hours: float

    @property
    def per_hour(self) -> float | None:
        return self.count / self.hours if self.hours > 0 else None

    @property
    def ci(self) -> tuple[float, float] | None:
        if self.hours <= 0:
            return None
        low, high = poisson_ci(self.count)
        return low / self.hours, high / self.hours


@dataclass
class H2Row:
    name: str
    target: str
    value: float | None
    ci: tuple[float, float] | None
    n: str
    passed: bool | None

    @property
    def verdict(self) -> str:
        return {True: "geçti", False: "geçmedi", None: "değerlendirilemedi"}[self.passed]


@dataclass
class Summary:
    scenario_sessions: int
    clean_sessions: int
    scenario: dict[str, Counts]          # senaryolu oturumlar, tür başına (fısıltı dahil)
    gaze_h2: Counts                      # en az H2_GAZE_MIN_SEC süren GAZE_AWAY etiketleri
    clean_hours: float
    clean_alarms: dict[str, int]         # temiz oturumlarda tür başına yanlış alarm
    clean_real: dict[str, int]           # temiz oturumlardaki etiketli gerçek olaylar
    cross: dict[str, dict[str, tuple[int, int]]]  # etiket türü → sistem türü → (örtüşen etiket, kaçırılanlarda)

    def alarm_rate(self, event_type: str | None = None) -> AlarmRate:
        count = sum(self.clean_alarms.values()) if event_type is None else self.clean_alarms[event_type]
        return AlarmRate(count, self.clean_hours)

    @property
    def speech_any(self) -> Counts:
        """Bilgi satırı: SPEECH ve fısıltı etiketleri birlikte (herhangi bir konuşma)."""
        s, w = self.scenario["SPEECH"], self.scenario[WHISPER]
        return Counts(s.labels + w.labels, s.tp + w.tp, s.fp, s.splits)

    def h2_rows(self) -> list[H2Row]:
        rows = []
        for t, target in H2_RECALL.items():
            c = self.gaze_h2 if t == "GAZE_AWAY" else self.scenario[t]
            name = f"{t} (≥ {H2_GAZE_MIN_SEC:g} sn) recall" if t == "GAZE_AWAY" else f"{t} recall"
            value = c.recall
            rows.append(H2Row(name, f"> {target:.2f}".replace(".", ","), value, c.recall_ci, f"{c.tp}/{c.labels}",
                              None if value is None else value > target))
        rate = self.alarm_rate()
        per_hour = rate.per_hour
        rows.append(H2Row("Temiz oturumlarda yanlış alarm / saat", f"< {H2_FALSE_ALARMS_PER_HOUR:g}", per_hour,
                          rate.ci, f"{rate.count} / {rate.hours:.2f} sa".replace(".", ","),
                          None if per_hour is None else per_hour < H2_FALSE_ALARMS_PER_HOUR))
        return rows


def summarize(sessions: list[SessionEval]) -> Summary:
    scenario = {t: Counts() for t in ROW_TYPES}
    gaze_h2 = Counts()
    clean_alarms = dict.fromkeys(SYSTEM_EVENT_TYPES, 0)
    clean_real = dict.fromkeys(ROW_TYPES, 0)
    cross: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    clean_hours = 0.0
    n_scenario = n_clean = 0

    for s in sessions:
        if s.clean:
            n_clean += 1
            clean_hours += s.duration_sec / 3600
            for t, te in s.by_type.items():
                clean_real[t] += len(te.labels)
                if t in clean_alarms:
                    clean_alarms[t] += len(te.false_alarms)
        else:
            n_scenario += 1
            for t, te in s.by_type.items():
                scenario[t].add(te)
            gaze = s.by_type["GAZE_AWAY"]
            long_ids = {id(lb) for lb in gaze.labels if lb.end_sec - lb.start_sec >= H2_GAZE_MIN_SEC}
            gaze_h2.labels += len(long_ids)
            gaze_h2.tp += sum(id(m.first) in long_ids for m in gaze.matched)
        for label_type, others, was_missed in s.cross:
            for o in others:
                cell = cross[label_type][o]
                cell[0] += 1
                cell[1] += was_missed

    return Summary(n_scenario, n_clean, scenario, gaze_h2, clean_hours, clean_alarms, clean_real,
                   {lt: {o: (c[0], c[1]) for o, c in row.items()} for lt, row in cross.items()})
