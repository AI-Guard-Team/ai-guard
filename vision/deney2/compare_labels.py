"""Deney 2 ikinci etiketleme (E7): iki etiketleyenin etiket dosyalarını karşılaştırır.

    cd vision
    .venv\\Scripts\\python -m deney2.compare_labels E:\\deney2\\P07_senaryolu_A_etiket_1.csv E:\\deney2\\P07_senaryolu_A_etiket_2.csv
    .venv\\Scripts\\python -m deney2.compare_labels --dir E:\\deney2

Her oturum iki kişi tarafından birbirinden bağımsız etiketlenir: `<session_id>_etiket_1.csv` (birinci etiketleyen) ve
`<session_id>_etiket_2.csv` (ikinci etiketleyen). Araç iki dosyayı doğrular, olayları eşleştirir ve uyuşmayan yerleri
listeler; iki kişi bu yerleri videodan birlikte yeniden izleyip D7'nin kullanacağı son `<session_id>_etiket.csv`'yi
yazar. Araç son dosyayı kendisi yazmaz: anlaşmazlığı video çözer.

Eşleştirme D7 ile aynı mantıkta (docs/deney2/README.md, "D7'ye notlar" 1): aynı türden iki etiket, biri iki yana
TOLERANCE_SEC genişletildiğinde örtüşüyorsa aynı olaydır. Eşleşen çiftte başlangıç ya da bitiş farkı TOLERANCE_SEC'ten
büyükse "sınır farkı" olarak listelenir.

Ölçüler (olay türü başına ve toplam):
- Olay uyumu: 2 × eşleşen / (1. etiketleyenin olay sayısı + 2.'nin olay sayısı). Olay tespitinde "olumsuz" sayılamadığı
  için kappa yerine kullanılan pozitif uyum (F1 ile aynı formül).
- Zaman kappası (kart E7): oturum 1 sn'lik dilimlere bölünür, her dilimde o tür "var/yok" olarak iki kişi arasında
  Cohen kappa. Dilimin yarısından fazlasını kaplayan etiket o dilimi "var" yapar. Formül scikit-learn'ün
  cohen_kappa_score'u ile aynı (testte karşılaştırılıyor); vision imajına scikit-learn eklenmesin diye elle yazıldı.
  Oturum süresi session_id'den (senaryolu 420 sn, temiz 300 sn).

Kayıtlar ve etiketler repoya girmez; araç yalnızca okur ve ekrana yazar. Kararlar: MIMARI-KARARLAR K-57.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from deney2.scenario import CLEAN_TOTAL_SEC, EVENT_TYPES, TOTAL_SEC

HEADER = ("session_id", "event_type", "start_sec", "end_sec")
TOLERANCE_SEC = 2.0     # D7 ile aynı (±2 sn)
LABEL_PRECISION_SEC = 0.1   # etiket kesinliği (yönerge: 0,1 sn yeterli)
KAPPA_SLICE_SEC = 1.0       # kart E7: kappa 1 sn'lik dilimler üzerinden
SESSION_RE = re.compile(r"P(0[1-9]|[1-9][0-9])_(senaryolu_[AB]|temiz)")
FILE_RE = re.compile(r"(?P<sid>P\d\d_(?:senaryolu_[AB]|temiz))_etiket_(?P<rater>[12])\.csv")


class LabelError(Exception):
    """Etiket dosyası biçime uymuyor."""


@dataclass(frozen=True)
class Label:
    event_type: str
    start_sec: float
    end_sec: float


@dataclass
class Match:
    first: Label
    second: Label

    @property
    def start_diff(self) -> float:
        return self.second.start_sec - self.first.start_sec

    @property
    def end_diff(self) -> float:
        return self.second.end_sec - self.first.end_sec

    @property
    def boundary_ok(self) -> bool:
        return abs(self.start_diff) <= TOLERANCE_SEC and abs(self.end_diff) <= TOLERANCE_SEC


@dataclass
class TypeResult:
    n_first: int = 0
    n_second: int = 0
    matches: list[Match] = field(default_factory=list)
    only_first: list[Label] = field(default_factory=list)
    only_second: list[Label] = field(default_factory=list)
    # Zaman kappası için 1 sn'lik dilim sayıları: (ikisi de var, yalnız 1, yalnız 2, ikisi de yok)
    slices: tuple[int, int, int, int] = (0, 0, 0, 0)

    @property
    def agreement(self) -> float | None:
        total = self.n_first + self.n_second
        return None if total == 0 else 2 * len(self.matches) / total

    @property
    def kappa(self) -> float | None:
        return cohen_kappa(*self.slices)


@dataclass
class SessionResult:
    session_id: str
    by_type: dict[str, TypeResult]

    @property
    def disagreements(self) -> int:
        return sum(len(r.only_first) + len(r.only_second) + sum(not m.boundary_ok for m in r.matches)
                   for r in self.by_type.values())


def session_duration(session_id: str) -> float:
    m = SESSION_RE.fullmatch(session_id)
    if not m:
        raise LabelError(f"session_id {session_id!r} P07_senaryolu_A ya da P08_temiz biçiminde olmalı")
    return TOTAL_SEC if m.group(2).startswith("senaryolu") else CLEAN_TOTAL_SEC


def read_labels(path: Path, expected_session: str | None = None,
                allow_zero_length: bool = False) -> tuple[str, list[Label]]:
    """Etiket dosyasını okur ve yönergedeki kurallara göre doğrular; ilk hatada LabelError.

    allow_zero_length: sistem çıktısı (D7, `_sistem.csv`) için. Tek ölçümlük bölümün süresi 0'dır (K-45), yani
    başlangıç = bitiş olabilir. Etiketlerde her zaman başlangıç < bitiş."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as e:
        raise LabelError(f"{path.name}: UTF-8 değil") from e
    lines = text.splitlines()
    if not lines:
        raise LabelError(f"{path.name}: dosya boş; olay yoksa da başlık satırı olmalı")
    if ";" in lines[0]:
        raise LabelError(f"{path.name}: ayırıcı noktalı virgül. Türkçe bölge ayarlı Excel ile kaydedilmiş olabilir; "
                         "metin düzenleyici ya da LibreOffice kullanın (ayırıcı virgül, ondalık nokta)")
    rows = list(csv.reader(lines))
    if tuple(c.strip() for c in rows[0]) != HEADER:
        raise LabelError(f"{path.name}: başlık {rows[0]}, {list(HEADER)} olmalı")

    session = expected_session
    duration = session_duration(session) if session else None
    labels: list[Label] = []
    for no, row in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        where = f"{path.name} satır {no}"
        if len(row) != len(HEADER):
            raise LabelError(f"{where}: {len(row)} sütun var, {len(HEADER)} olmalı (ondalık virgül kullanılmış olabilir)")
        sid, event_type, start_txt, end_txt = (c.strip() for c in row)
        if session is None:
            session, duration = sid, session_duration(sid)
        elif sid != session:
            raise LabelError(f"{where}: session_id {sid!r}, dosyadaki oturum {session!r}")
        if event_type not in EVENT_TYPES:
            raise LabelError(f"{where}: olay türü {event_type!r}; yalnızca {', '.join(EVENT_TYPES)}")
        try:
            start, end = float(start_txt), float(end_txt)
        except ValueError as e:
            raise LabelError(f"{where}: zaman sayı değil ({start_txt!r}, {end_txt!r}); ondalık ayırıcı nokta olmalı") from e
        if not (0 <= start <= end if allow_zero_length else 0 <= start < end):
            rule = "0 ≤ başlangıç ≤ bitiş" if allow_zero_length else "0 ≤ başlangıç < bitiş"
            raise LabelError(f"{where}: başlangıç {start}, bitiş {end}; {rule} olmalı")
        if duration is not None and end > duration + LABEL_PRECISION_SEC:
            raise LabelError(f"{where}: bitiş {end} sn, oturum {duration} sn")
        if labels and start < labels[-1].start_sec:
            raise LabelError(f"{where}: satırlar başlangıca göre sıralı değil")
        labels.append(Label(event_type, start, end))
    if session is None:
        raise LabelError(f"{path.name}: olay yok ve oturum adı bilinmiyor; dosya adı <session_id>_etiket_1.csv olmalı")
    return session, labels


def overlaps(a: Label, b: Label, tolerance: float = TOLERANCE_SEC) -> bool:
    """a iki yana tolerance genişletildiğinde b ile örtüşüyor mu."""
    return a.start_sec - tolerance < b.end_sec and b.start_sec < a.end_sec + tolerance


def match_type(first: list[Label], second: list[Label]) -> tuple[list[Match], list[Label], list[Label]]:
    """Aynı türdeki etiketleri birebir eşleştirir; önce başlangıcı en yakın çiftler."""
    candidates = sorted(
        ((abs(a.start_sec - b.start_sec) + abs(a.end_sec - b.end_sec), i, j)
         for i, a in enumerate(first) for j, b in enumerate(second) if overlaps(a, b)),
    )
    used_first: set[int] = set()
    used_second: set[int] = set()
    matches = []
    for _, i, j in candidates:
        if i in used_first or j in used_second:
            continue
        used_first.add(i)
        used_second.add(j)
        matches.append(Match(first[i], second[j]))
    matches.sort(key=lambda m: m.first.start_sec)
    only_first = [a for i, a in enumerate(first) if i not in used_first]
    only_second = [b for j, b in enumerate(second) if j not in used_second]
    return matches, only_first, only_second


def slice_counts(first: list[Label], second: list[Label], duration: float) -> tuple[int, int, int, int]:
    """(ikisi de var, yalnız 1, yalnız 2, ikisi de yok) dilim sayıları; masks() ile aynı dilimleme."""
    a, b = masks(first, second, duration)
    both = sum(x and y for x, y in zip(a, b))
    only_a = sum(x and not y for x, y in zip(a, b))
    only_b = sum(y and not x for x, y in zip(a, b))
    return both, only_a, only_b, len(a) - both - only_a - only_b


def masks(first: list[Label], second: list[Label], duration: float) -> tuple[list[bool], list[bool]]:
    """Her 1 sn'lik dilim için iki etiketleyenin var/yok dizisi (scikit-learn'e de verilebilir)."""
    n = round(duration / KAPPA_SLICE_SEC)

    def mask(labels: list[Label]) -> list[bool]:
        m = [False] * n
        for lb in labels:
            for k in range(max(0, round(lb.start_sec / KAPPA_SLICE_SEC)), min(n, round(lb.end_sec / KAPPA_SLICE_SEC))):
                m[k] = True
        return m

    return mask(first), mask(second)


def cohen_kappa(both: int, only_a: int, only_b: int, neither: int) -> float | None:
    """İkili (var/yok) Cohen kappa. İki kişi de hiç işaretlemediyse ya da beklenen uyum 1 ise tanımsız (None)."""
    n = both + only_a + only_b + neither
    if n == 0 or both + only_a + only_b == 0:
        return None
    observed = (both + neither) / n
    p_a, p_b = (both + only_a) / n, (both + only_b) / n
    expected = p_a * p_b + (1 - p_a) * (1 - p_b)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def compare(session_id: str, first: list[Label], second: list[Label]) -> SessionResult:
    duration = session_duration(session_id)
    by_type: dict[str, TypeResult] = {}
    for t in EVENT_TYPES:
        a = [lb for lb in first if lb.event_type == t]
        b = [lb for lb in second if lb.event_type == t]
        matches, only_a, only_b = match_type(a, b)
        by_type[t] = TypeResult(len(a), len(b), matches, only_a, only_b, slice_counts(a, b, duration))
    return SessionResult(session_id, by_type)


def compare_files(path_1: Path, path_2: Path) -> SessionResult:
    sid_1 = _session_from_name(path_1)
    sid_2 = _session_from_name(path_2)
    if sid_1 and sid_2 and sid_1 != sid_2:
        raise LabelError(f"Dosyalar farklı oturumların: {sid_1} ve {sid_2}")
    session_1, first = read_labels(path_1, sid_1 or sid_2)
    session_2, second = read_labels(path_2, session_1)
    return compare(session_2, first, second)


def find_pairs(folder: Path) -> tuple[list[tuple[Path, Path]], list[str]]:
    """Klasördeki _etiket_1 / _etiket_2 dosyalarını eşler; eşi olmayanları uyarı olarak döner."""
    found: dict[str, dict[str, Path]] = defaultdict(dict)
    for p in sorted(folder.iterdir()):
        m = FILE_RE.fullmatch(p.name)
        if m:
            found[m.group("sid")][m.group("rater")] = p
    pairs, warnings = [], []
    for sid, files in sorted(found.items()):
        if set(files) == {"1", "2"}:
            pairs.append((files["1"], files["2"]))
        else:
            missing = "2" if "1" in files else "1"
            warnings.append(f"{sid}: {missing}. etiketleyenin dosyası yok ({sid}_etiket_{missing}.csv)")
    return pairs, warnings


def total(results: list[SessionResult]) -> dict[str, TypeResult]:
    """Oturumların toplamı (olay türü başına); dilim sayıları da toplanır."""
    out = {t: TypeResult() for t in EVENT_TYPES}
    for r in results:
        for t, tr in r.by_type.items():
            o = out[t]
            o.n_first += tr.n_first
            o.n_second += tr.n_second
            o.matches += tr.matches
            o.only_first += tr.only_first
            o.only_second += tr.only_second
            o.slices = tuple(x + y for x, y in zip(o.slices, tr.slices))  # type: ignore[assignment]
    return out


# ---------- Çıktı ----------

def _fmt(value: float | None) -> str:
    return "  -  " if value is None else f"{value:5.2f}"


def _t(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"{int(m):02d}:{s:04.1f}"


def summary_table(by_type: dict[str, TypeResult]) -> list[str]:
    lines = [f"{'Olay türü':<16} {'1.':>3} {'2.':>3} {'Eşleşen':>7} {'Uyum':>5} {'Kappa':>5} {'Sınır':>5}"]
    for t, r in by_type.items():
        boundary = sum(not m.boundary_ok for m in r.matches)
        lines.append(f"{t:<16} {r.n_first:>3} {r.n_second:>3} {len(r.matches):>7} {_fmt(r.agreement)} "
                     f"{_fmt(r.kappa)} {boundary:>5}")
    all_first = sum(r.n_first for r in by_type.values())
    all_second = sum(r.n_second for r in by_type.values())
    all_matched = sum(len(r.matches) for r in by_type.values())
    agreement = None if all_first + all_second == 0 else 2 * all_matched / (all_first + all_second)
    lines.append(f"{'Toplam':<16} {all_first:>3} {all_second:>3} {all_matched:>7} {_fmt(agreement)}")
    return lines


def disagreement_lines(result: SessionResult) -> list[str]:
    rows: list[tuple[float, str]] = []
    for t, r in result.by_type.items():
        for lb in r.only_first:
            rows.append((lb.start_sec, f"{_t(lb.start_sec)}–{_t(lb.end_sec)}  {t:<15} yalnızca 1. etiketleyen"))
        for lb in r.only_second:
            rows.append((lb.start_sec, f"{_t(lb.start_sec)}–{_t(lb.end_sec)}  {t:<15} yalnızca 2. etiketleyen"))
        for m in r.matches:
            if not m.boundary_ok:
                text = (f"{_t(m.first.start_sec)}–{_t(m.first.end_sec)}  {t:<15} sınır farkı: başlangıç "
                        f"{m.start_diff:+.1f} sn, bitiş {m.end_diff:+.1f} sn "
                        f"(2.: {_t(m.second.start_sec)}–{_t(m.second.end_sec)})")
                rows.append((m.first.start_sec, text))
    return [text for _, text in sorted(rows)]


def report_session(result: SessionResult) -> list[str]:
    lines = [f"== {result.session_id}", *summary_table(result.by_type)]
    diffs = disagreement_lines(result)
    if diffs:
        lines += ["", f"Yeniden izlenecek yerler ({len(diffs)}):", *(f"  {d}" for d in diffs)]
    else:
        lines += ["", "Uyuşmayan yer yok; iki dosyadan biri son etiket olarak kullanılabilir."]
    return lines


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path, help="<session_id>_etiket_1.csv ve <session_id>_etiket_2.csv")
    parser.add_argument("--dir", type=Path, help="klasördeki bütün _etiket_1 / _etiket_2 çiftlerini karşılaştır")
    args = parser.parse_args(argv)

    if bool(args.files) == bool(args.dir):
        parser.error("ya iki dosya ya da --dir verin")
    if args.files and len(args.files) != 2:
        parser.error("iki dosya verin: önce 1. etiketleyenin, sonra 2. etiketleyenin")

    if args.files:
        pairs, warnings = [(args.files[0], args.files[1])], []
    else:
        if not args.dir.is_dir():
            parser.error(f"klasör yok: {args.dir}")
        pairs, warnings = find_pairs(args.dir)
        if not pairs:
            print(f"{args.dir}: _etiket_1.csv / _etiket_2.csv çifti bulunamadı")
            for w in warnings:
                print(f"UYARI: {w}")
            return 1

    results, errors = [], []
    for p1, p2 in pairs:
        try:
            results.append(compare_files(p1, p2))
        except (LabelError, OSError) as e:
            errors.append(str(e))

    for r in results:
        print("\n".join(report_session(r)))
        print()
    if len(results) > 1:
        print(f"== Toplam ({len(results)} oturum)")
        print("\n".join(summary_table(total(results))))
        print()
    for w in warnings:
        print(f"UYARI: {w}")
    for e in errors:
        print(f"HATA: {e}")
    return 2 if errors else 0


def _session_from_name(path: Path) -> str | None:
    m = FILE_RE.fullmatch(path.name)
    return m.group("sid") if m else None


if __name__ == "__main__":
    raise SystemExit(main())
