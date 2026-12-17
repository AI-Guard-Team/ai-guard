"""Deney 2 analizi (D7, H2): kayıtları gerçek sistemden geçirir, olayları etiketlerle karşılaştırır.

    cd vision
    .venv\\Scripts\\python -m deney2.analyze --root T:\\deney2
    .venv\\Scripts\\python -m deney2.analyze --root T:\\deney2 --exclude P08_temiz --exclude-reason "gönüllü sürekli başını eğdi"
    .venv\\Scripts\\python -m deney2.analyze --root T:\\deney2 --md ..\\docs\\deney2\\sonuclar.md

Adımlar (MIMARI-KARARLAR K-61):
1. `--root` klasörünün **kendisindeki** `<session_id>.mkv` dosyaları; alt klasörlere (ayar\\, hatali\\) girilmez. Aynı
   oturum iki kez bulunursa (ör. aynı gönüllünün hem A hem B senaryolu kaydı) hata.
2. Etiket: `<session_id>_etiket.csv` (uzlaşılmış), yoksa `_etiket_1.csv`. Etiketi olmayan oturum atlanır ve
   "etiketsiz" listelenir; `_etiket_2.csv` var ama `_etiket.csv` yoksa "uzlaşma bekleyen" listelenir.
3. Ölçüm (deney2.measure): `<session_id>_olcum.jsonl` videonun yanına. Tamamlanmış ve aynı eşik/model/video ile
   üretilmiş dosya yeniden ölçülmez; farklıysa `--yeniden-olc` olmadan üzerine yazılmaz. İlerleme ve kalan süre
   stderr'e yazılır.
4. Olaylar API'nin C# kurallarıyla (deney2.replay): `<session_id>_sistem.csv`.
5. Eşleştirme ve metrikler (deney2.evaluate), rapor (deney2.report):
   - `--root` içine `deney2_analiz.md` (toplu tablo + oturum tablosu) ve `deney2_analiz_oturumlar.csv`;
   - `--md` verilirse yalnızca toplu tablo (oturum kimliği yok). Repo içinde yalnızca docs/deney2/sonuclar.md'ye
     yazılabilir.

Video, ses, etiket ve ara dosyalar repoya girmez: `--root` repo içindeyse komut çalışmaz.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from deney2 import measure, replay
from deney2.compare_labels import SESSION_RE, Label, LabelError, read_labels
from deney2.evaluate import (
    ALL_SPLIT_TYPES,
    MAIN_SPLIT_TYPES,
    SessionEval,
    evaluate_session,
    summarize,
)
from deney2.record_session import REPO_ROOT, UsageError, validate_output_dir
from deney2.report import (
    SESSION_COLUMNS,
    RunInfo,
    session_csv_rows,
    session_markdown,
    summary_markdown,
)

VIDEO_RE = re.compile(r"(?P<p>P\d\d)_(?P<kind>senaryolu_(?P<order>[AB])|temiz)\.mkv", re.IGNORECASE)
REPO_SUMMARY = REPO_ROOT / "docs" / "deney2" / "sonuclar.md"
LOCAL_REPORT = "deney2_analiz.md"
LOCAL_SESSIONS = "deney2_analiz_oturumlar.csv"


class AnalysisError(Exception):
    """Analiz başlayamaz (ör. aynı oturum iki kez)."""


@dataclass
class Session:
    session_id: str
    video: Path
    labels_path: Path | None = None
    labels: list[Label] | None = None


def canonical_session_id(name: str) -> str | None:
    """Dosya adından session_id (P07_senaryolu_A, P08_temiz); uymayan ad (P00_deneme, notlar) için None."""
    m = VIDEO_RE.fullmatch(name)
    if not m:
        return None
    kind = "temiz" if m.group("kind").lower() == "temiz" else f"senaryolu_{m.group('order').upper()}"
    sid = f"{m.group('p').upper()}_{kind}"
    return sid if SESSION_RE.fullmatch(sid) else None


def index_videos(paths: list[Path]) -> dict[str, Path]:
    """Videoları session_id'ye göre eşler. Aynı oturum iki kez ya da aynı gönüllünün iki senaryolu kaydı hatadır."""
    found: dict[str, list[Path]] = {}
    for p in paths:
        sid = canonical_session_id(p.name)
        if sid:
            found.setdefault(sid, []).append(p)
    problems = [f"{sid}: {', '.join(sorted(q.name for q in ps))}" for sid, ps in sorted(found.items()) if len(ps) > 1]
    scenario: dict[str, list[str]] = {}
    for sid in found:
        if "_senaryolu_" in sid:
            scenario.setdefault(sid[:3], []).append(sid)
    problems += [f"{p}: hem {' hem '.join(sorted(s))}" for p, s in sorted(scenario.items()) if len(s) > 1]
    if problems:
        raise AnalysisError("Aynı oturum birden fazla kez bulundu; fazlasını klasörden çıkarın (ör. hatali\\):\n  "
                            + "\n  ".join(problems))
    return {sid: ps[0] for sid, ps in sorted(found.items())}


def find_videos(root: Path) -> dict[str, Path]:
    """Yalnızca klasörün kendisi; alt klasörler (ayar\\, hatali\\) taranmaz."""
    return index_videos([p for p in root.iterdir() if p.is_file()])


def label_source(root: Path, sid: str) -> tuple[Path | None, str]:
    """(etiket dosyası, durum): durum 'etiket', 'etiket_1', 'uzlasma' (yalnızca _1/_2 var) ya da 'etiketsiz'."""
    final = root / f"{sid}_etiket.csv"
    if final.is_file():
        return final, "etiket"
    if (root / f"{sid}_etiket_2.csv").is_file():
        return None, "uzlasma"
    first = root / f"{sid}_etiket_1.csv"
    if first.is_file():
        return first, "etiket_1"
    return None, "etiketsiz"


def check_md_path(path: Path) -> Path:
    """Repo içinde yalnızca docs/deney2/sonuclar.md; repo dışında herhangi bir yer."""
    resolved = path.resolve()
    if resolved.is_relative_to(REPO_ROOT.resolve()) and resolved != REPO_SUMMARY.resolve():
        raise UsageError(f"--md repo içinde yalnızca {REPO_SUMMARY.relative_to(REPO_ROOT)} olabilir: {path}")
    if not resolved.parent.is_dir():
        raise UsageError(f"--md klasörü yok: {resolved.parent}")
    return resolved


# ---------- Ölçüm ve ilerleme ----------

class ProgressPrinter:
    """Toplam ve oturum ilerlemesi, kalan süre tahmini (o ana kadarki hıza göre)."""

    def __init__(self, total_ticks: int, stream=sys.stderr) -> None:
        self.total = max(1, total_ticks)
        self.done_before = 0
        self.start = time.perf_counter()
        self.stream = stream
        self.label = ""

    def begin(self, label: str) -> None:
        self.label = label

    def __call__(self, done: int, total: int) -> None:
        done_all = self.done_before + done
        elapsed = time.perf_counter() - self.start
        eta = elapsed / done_all * (self.total - done_all) if done_all else 0
        self.stream.write(f"\r{self.label}: {done}/{total} | toplam %{100 * done_all / self.total:4.1f} | "
                          f"geçen {elapsed / 60:4.1f} dk, kalan ~{eta / 60:4.1f} dk   ")
        self.stream.flush()

    def end(self, ticks: int) -> None:
        self.done_before += ticks
        self.stream.write("\n")


def expected_ticks(sid: str) -> int:
    """İlerleme için tahmin: kare + ses satırı (senaryolu 420, temiz 300 sn)."""
    return 2 * (300 if sid.endswith("_temiz") else 420)


def run_measurements(sessions: list[Session], rebuild: bool, info: RunInfo, model_dir: Path) -> dict[str, Path]:
    """Ölçülmüş (ya da önbellekte geçerli) oturumların ölçüm dosyaları."""
    from app.audio_service import AudioThresholds
    from app.config import get_settings
    from app.frame_service import FrameThresholds

    thresholds = get_settings().thresholds
    fp = measure.fingerprint(thresholds, model_dir)
    ready: dict[str, Path] = {}
    pending: list[Session] = []
    for s in sessions:
        path = measure.measurement_path(s.video, s.session_id)
        if measure.is_current(path, s.video, fp):
            ready[s.session_id] = path
        elif path.exists() and not rebuild and measure.read_header(path) is not None:
            info.errors.append(f"{s.session_id}: ölçüm dosyası başka eşik/model/videoyla üretilmiş "
                               f"({path.name}); yeniden ölçmek için --yeniden-olc")
        else:
            pending.append(s)

    print(f"{len(ready)} oturumun ölçümü hazır, {len(pending)} oturum ölçülecek.", file=sys.stderr)
    if not pending:
        return ready

    from app.models import load_models

    models = load_models(model_dir)
    frame_th, audio_th = FrameThresholds.from_config(thresholds), AudioThresholds.from_config(thresholds)
    progress = ProgressPrinter(sum(expected_ticks(s.session_id) for s in pending))
    for i, s in enumerate(pending, 1):
        progress.begin(f"[{i}/{len(pending)}] {s.session_id}")
        try:
            ready[s.session_id] = measure.measure_session(models, s.video, s.session_id, fp, frame_th, audio_th,
                                                          progress)
        except (OSError, EOFError, ValueError) as e:
            info.errors.append(f"{s.session_id}: ölçülemedi ({e})")
        progress.end(expected_ticks(s.session_id))
    return ready


def measurement_duration(path: Path) -> float:
    head = measure.read_header(path)
    if head is None:
        raise ValueError(f"{path.name}: ölçüm dosyası yarım")
    return float(head["durationSec"])


# ---------- Komut ----------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m deney2.analyze", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, required=True, help="kayıtların klasörü (ör. T:\\deney2); alt klasörlere girilmez")
    parser.add_argument("--exclude", action="append", default=[], metavar="SESSION_ID",
                        help="analizden çıkarılacak oturum (duyarlılık analizi); birden fazla verilebilir")
    parser.add_argument("--exclude-reason", help="toplu raporda yazılacak gerekçe (P kodu yazmayın)")
    parser.add_argument("--md", type=Path, help="toplu tablo (oturum kimliği yok); repo içinde yalnızca "
                                                 "docs/deney2/sonuclar.md")
    parser.add_argument("--yeniden-olc", action="store_true",
                        help="eşik, model ya da video değiştiği için eski ölçüm dosyalarının üzerine yaz")
    parser.add_argument("--limit", type=int, help="yalnızca ilk N oturum (deneme için)")
    parser.add_argument("--model-dir", type=Path, default=measure_model_dir())
    return parser


def measure_model_dir() -> Path:
    return REPO_ROOT / "vision" / "models"


def collect(root: Path, exclude: list[str], limit: int | None, info: RunInfo) -> list[Session]:
    videos = find_videos(root)
    unknown = sorted(set(exclude) - set(videos))
    for sid in unknown:
        print(f"UYARI: --exclude {sid}: bu oturumun videosu yok", file=sys.stderr)
    sessions = []
    for sid, video in videos.items():
        if sid in exclude:
            info.excluded.append(sid)
            continue
        path, status = label_source(root, sid)
        if status == "etiketsiz":
            info.unlabeled.append(sid)
            continue
        if status == "uzlasma":
            info.awaiting_consensus.append(sid)
            continue
        try:
            _, labels = read_labels(path, sid)
        except (LabelError, OSError) as e:
            info.errors.append(f"{sid}: etiket dosyası okunamadı ({e})")
            continue
        info.label_sources[f"_{status}.csv"] = info.label_sources.get(f"_{status}.csv", 0) + 1
        sessions.append(Session(sid, video, path, labels))
    return sessions[:limit] if limit is not None else sessions


def analyze(root: Path, exclude: list[str], rebuild: bool = False, limit: int | None = None,
            model_dir: Path | None = None, info: RunInfo | None = None):
    """Bütün adımlar; (ana değerlendirme, duyarlılık değerlendirmesi, bilgi) döner."""
    info = info or RunInfo()
    sessions = collect(root, exclude, limit, info)
    measured = run_measurements(sessions, rebuild, info, model_dir or measure_model_dir())
    todo = [s for s in sessions if s.session_id in measured]
    pairs = [(measured[s.session_id], replay.system_path(measured[s.session_id], s.session_id)) for s in todo]
    outputs = replay.run(pairs)

    main_evals: list[SessionEval] = []
    sens_evals: list[SessionEval] = []
    for s in todo:
        out = outputs.get(s.session_id)
        if out is None:
            info.errors.append(f"{s.session_id}: tekrar oynatma sonucu yok")
            continue
        for k, v in out.other.items():
            info.other_events[k] = info.other_events.get(k, 0) + v
        try:
            system = replay.read_system(out.path, s.session_id)
            duration = measurement_duration(measured[s.session_id])
        except (LabelError, OSError, ValueError) as e:
            info.errors.append(f"{s.session_id}: sistem çıktısı okunamadı ({e})")
            continue
        main_evals.append(evaluate_session(s.session_id, s.labels, system, duration, MAIN_SPLIT_TYPES))
        sens_evals.append(evaluate_session(s.session_id, s.labels, system, duration, ALL_SPLIT_TYPES))
    return main_evals, sens_evals, info


def write_local_reports(root: Path, main_evals, sens_evals, info: RunInfo) -> tuple[Path, Path]:
    summary_lines = summary_markdown(summarize(main_evals), summarize(sens_evals), info)
    report = root / LOCAL_REPORT
    report.write_text("\n".join([*summary_lines, "", *session_markdown(main_evals, info)]) + "\n", encoding="utf-8")
    table = root / LOCAL_SESSIONS
    with open(table, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SESSION_COLUMNS)
        writer.writeheader()
        writer.writerows(session_csv_rows(main_evals))
    return report, table


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows'ta Türkçe karakter çökmesin
        stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        root = validate_output_dir(args.root)
        md = check_md_path(args.md) if args.md else None
        main_evals, sens_evals, info = analyze(root, args.exclude, args.yeniden_olc, args.limit, args.model_dir,
                                               RunInfo(exclude_reason=args.exclude_reason))
    except (UsageError, AnalysisError, replay.ReplayError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 2

    if not main_evals:
        print("Analiz edilecek oturum yok (etiketli ve ölçülmüş).", file=sys.stderr)
    summary = summary_markdown(summarize(main_evals), summarize(sens_evals), info)
    print("\n".join(summary))
    report, table = write_local_reports(root, main_evals, sens_evals, info)
    print(f"\nOturum raporu: {report}\nOturum tablosu: {table}", file=sys.stderr)
    if md:
        md.write_text("\n".join(summary) + "\n", encoding="utf-8")
        print(f"Toplu tablo: {md}", file=sys.stderr)
    for name, ids in (("Etiketsiz", info.unlabeled), ("Uzlaşma bekleyen", info.awaiting_consensus),
                      ("Hariç tutulan", info.excluded)):
        if ids:
            print(f"{name}: {', '.join(ids)}", file=sys.stderr)
    for e in info.errors:
        print(f"HATA: {e}", file=sys.stderr)
    return 1 if info.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
