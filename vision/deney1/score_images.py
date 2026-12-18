"""CelebA-Spoof test alt kümesinde görüntü başına canlılık skoru (D6) → CSV. Tabloları report.py üretir.

    cd vision
    .venv\\Scripts\\python -m deney1.score_images --root C:\\datasets\\celeba-spoof --summary
    .venv\\Scripts\\python -m deney1.score_images --root C:\\datasets\\celeba-spoof --out C:\\datasets\\d6\\skorlar.csv
    .venv\\Scripts\\python -m deney1.report C:\\datasets\\d6\\skorlar.csv --out ..\\docs\\deney1\\sonuc-celeba-spoof.md

Hat servisinkiyle aynı, aynı fonksiyonlar aynı sırayla (app/face_service.py verify, MIMARI-KARARLAR K-28, K-29):
app.images.decode_bytes → MediaPipe Face Landmarker → tek yüz varsa iki MiniFASNet (kendi ölçekleriyle kırpma,
80×80, BGR, 0–255) → skor 0–1 aralığına kırpılır. Görüntü tek kareli bir doğrulama gibi işlenir, servisin
sırasıyla: kare sınırını aşarsa VALIDATION_ERROR (çözülmeden), çözülemezse INVALID_IMAGE, yüz yoksa NO_FACE,
birden fazla yüz varsa MULTIPLE_FACES. Servisle eşdeğerlik testi: tests/test_deney1_score.py.

Eşik CSV'nin her satırına config.yaml'dan (verify.liveness_threshold) yazılır; betikte eşik sayısı yok.

--only-present: etiket dosyasında olup diskte olmayan görüntüler atlanır (bölünmüş arşivin yalnızca bir kısmı
indirildiyse, celeba_zip extract --available-only). Kapsam ("test kümesinin alt kümesi: N/T görüntü") özete,
CSV'nin ilk satırına ("# kapsam: N/T …", sütun başlığından önce) ve report.py ile rapora yazılır. Bayrak yoksa
eksik görüntüde durulur ve CSV'de kapsam satırı olmaz.
CSV'de görüntü yok, yalnızca göreli yol, etiketler ve skorlar; yine de veri setinden türetildiği için repo içine
yazılmaz (lisans: türetilmiş veri dağıtılmaz).
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.errors import ServiceError
from app.images import MAX_FRAME_B64, base64_length, decode_bytes
from deney1 import celeba_spoof

VISION_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = VISION_DIR.parent

OK, NO_FACE, MULTIPLE_FACES, INVALID_IMAGE = "OK", "NO_FACE", "MULTIPLE_FACES", "INVALID_IMAGE"
# Servisin kare sınırını aşan görüntü: /internal/face/verify şemada (app/schemas.py, Frame) 422 VALIDATION_ERROR
# döner, hiçbir model çalışmaz. Durum adı servisin hata koduyla aynı.
VALIDATION_ERROR = "VALIDATION_ERROR"
STATUSES = (OK, NO_FACE, MULTIPLE_FACES, INVALID_IMAGE, VALIDATION_ERROR)

COLUMNS = ("path", "live", "spoof_type", "illumination", "environment", "status", "face_count", "score",
           "p0", "p1", "p2", "threshold")

# --only-present: CSV'nin ilk satırı (sütun başlığından önce). Bayrak yoksa yazılmaz, CSV eskisiyle aynı.
COVERAGE_PREFIX = "# kapsam: "
COVERAGE_RE = re.compile(r"# kapsam: (\d+)/(\d+)(?:\D|$)")


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


@dataclass(frozen=True)
class Coverage:
    """Skorlanan görüntü sayısı / etiket dosyasındaki görüntü sayısı (test kümesinin alt kümesi)."""
    present: int
    labeled: int

    @property
    def missing(self) -> int:
        return self.labeled - self.present

    def text(self) -> str:
        return f"test kümesinin alt kümesi: {fmt_int(self.present)}/{fmt_int(self.labeled)} görüntü"

    def csv_line(self) -> str:
        return (f"{COVERAGE_PREFIX}{self.present}/{self.labeled} ({self.text()}; etiket dosyasındaki diğer "
                f"{fmt_int(self.missing)} görüntü skorlanmadı, --only-present)\n")

    @classmethod
    def parse(cls, line: str) -> Coverage:
        m = COVERAGE_RE.match(line)
        if not m or not 0 < int(m[1]) <= int(m[2]):
            raise ValueError(f"Kapsam satırı okunamadı: {line.strip()!r}")
        return cls(int(m[1]), int(m[2]))


@dataclass(frozen=True)
class ImageScore:
    status: str
    face_count: int
    score: float | None = None
    probabilities: tuple[float, float, float] | None = None


def score_image(models, image: np.ndarray) -> ImageScore:
    """face_service.verify'ın tek karelik karşılığı (kurallar 2–5): yüz sayısı, sonra canlılık."""
    faces = models.face.predict(image)
    if faces.count == 0:
        return ImageScore(NO_FACE, 0)
    if faces.count > 1:
        return ImageScore(MULTIPLE_FACES, faces.count)
    result = models.liveness.predict(image, faces.largest.box)
    score = float(np.clip(float(result.score), 0.0, 1.0))
    return ImageScore(OK, 1, score, tuple(float(p) for p in result.probabilities))


def frame_too_large(n_bytes: int) -> bool:
    """Servisin kuralı: kare base64 olarak MAX_FRAME_B64 (1 MiB'ın karşılığı, 1 398 104) karakterden uzun olamaz.

    Kural baytla değil base64 uzunluğuyla işlediği için 1 MiB'ı 1–2 bayt aşan dosya servisten geçer
    (4 · ⌈n / 3⌉ aynı kalır); betik servisle birebir aynı olsun diye aynı hesabı yapar. api kareyi bayta göre
    (1 MiB) daha önce reddeder; aradaki 2 baytlık fark sonuçları etkilemez.
    """
    return base64_length(n_bytes) > MAX_FRAME_B64


def score_bytes(models, data: bytes) -> ImageScore:
    if frame_too_large(len(data)):  # serviste şema doğrulaması görüntü çözülmeden önce
        return ImageScore(VALIDATION_ERROR, 0)
    try:
        image = decode_bytes(data)
    except ServiceError:
        return ImageScore(INVALID_IMAGE, 0)
    return score_image(models, image)


def csv_row(sample: celeba_spoof.Sample, result: ImageScore, threshold: float) -> dict:
    probs = result.probabilities or (None, None, None)
    return {
        "path": sample.path, "live": int(sample.live), "spoof_type": sample.spoof_type,
        "illumination": sample.illumination, "environment": sample.environment,
        "status": result.status, "face_count": result.face_count,
        # repr: tam hassasiyet; eşiğe çok yakın bir skor yuvarlanıp karar değiştirmesin.
        "score": "" if result.score is None else repr(result.score),
        "p0": "" if probs[0] is None else repr(probs[0]),
        "p1": "" if probs[1] is None else repr(probs[1]),
        "p2": "" if probs[2] is None else repr(probs[2]),
        "threshold": repr(float(threshold)),
    }


def score_all(models, root: Path, samples: list[celeba_spoof.Sample], threshold: float, out: Path,
              log=None, coverage: Coverage | None = None) -> dict[str, int]:
    """Her örneği skorlar, CSV'ye yazar; durum sayılarını döner. coverage verilirse ilk satır kapsam satırı."""
    counts = dict.fromkeys(STATUSES, 0)
    start = time.perf_counter()
    with open(out, "x", newline="", encoding="utf-8") as f:  # "x": var olan dosyanın üzerine yazılmaz
        if coverage is not None:
            f.write(coverage.csv_line())
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for i, sample in enumerate(samples, 1):
            result = score_bytes(models, celeba_spoof.resolve(root, sample).read_bytes())
            counts[result.status] += 1
            writer.writerow(csv_row(sample, result, threshold))
            if log and (i % 1000 == 0 or i == len(samples)):
                log(f"  {i}/{len(samples)} görüntü, {time.perf_counter() - start:.0f} sn")
    return counts


def is_inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m deney1.score_images", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, required=True, help="CelebA-Spoof klasörü (Data/ ve metas/ burada)")
    parser.add_argument("--labels", type=Path, help=f"etiket dosyası (varsayılan <root>/{celeba_spoof.LABEL_FILE})")
    parser.add_argument("--out", type=Path, help="çıktı CSV'si (repo dışında; var olan dosyanın üzerine yazılmaz)")
    parser.add_argument("--summary", action="store_true", help="yalnızca etiket özetini yaz (model yüklenmez)")
    parser.add_argument("--limit", type=int, help="yalnızca ilk N görüntü (deneme için; yola göre sıralı)")
    parser.add_argument("--only-present", action="store_true",
                        help="etiket dosyasında olup diskte olmayan görüntüleri atla (arşivin yalnızca bir kısmı "
                             "indirildiyse); kapsam özete, CSV'nin ilk satırına ve rapora yazılır")
    parser.add_argument("--model-dir", type=Path, default=VISION_DIR / "models")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows'ta dosyaya yönlendirmede Türkçe karakter çökmesin
        stream.reconfigure(encoding="utf-8")

    labels = args.labels or args.root.joinpath(*celeba_spoof.LABEL_FILE.parts)
    if not args.root.is_dir() or not labels.is_file():
        print(f"Bulunamadı: {args.root} klasörü ve {labels} dosyası olmalı (docs/deney1/README.md).",
              file=sys.stderr)
        return 2
    try:
        samples = celeba_spoof.read_labels(labels)
    except (celeba_spoof.LabelError, ValueError) as e:
        print(f"Etiket dosyası okunamadı: {e}", file=sys.stderr)
        return 2
    coverage = None
    if args.only_present:
        labeled = len(samples)
        samples = [s for s in samples if celeba_spoof.resolve(args.root, s).is_file()]
        if not samples:
            print(f"Etiket dosyasındaki {labeled} görüntünün hiçbiri diskte yok: {args.root}", file=sys.stderr)
            return 2
        coverage = Coverage(len(samples), labeled)
        print(f"Kapsam: {coverage.text()}; diskte olmayan {fmt_int(coverage.missing)} görüntü atlandı.",
              file=sys.stderr)
    if args.summary:
        if coverage is not None:
            print(f"Kapsam: {coverage.text()} (diskte olmayan {fmt_int(coverage.missing)} görüntü atlandı)\n")
        print(celeba_spoof.label_summary(samples))
        return 0

    if args.out is None:
        print("--out zorunlu (ya da --summary).", file=sys.stderr)
        return 2
    if is_inside(args.out, REPO_ROOT):
        print(f"Çıktı repo içinde olamaz: {args.out}", file=sys.stderr)
        return 2
    if args.out.exists():
        print(f"Dosya zaten var, üzerine yazılmaz: {args.out}", file=sys.stderr)
        return 2
    if not args.out.parent.is_dir():
        print(f"Çıktı klasörü yok: {args.out.parent}", file=sys.stderr)
        return 2
    if args.limit is not None:
        samples = samples[:args.limit]
        if coverage is not None:
            coverage = Coverage(len(samples), coverage.labeled)
    missing = [s.path for s in samples if not celeba_spoof.resolve(args.root, s).is_file()]
    if missing:
        print(f"{len(missing)} görüntü eksik, ör. {missing[0]}", file=sys.stderr)
        return 2

    # Ağır içe aktarmalar burada: --summary model ve mediapipe olmadan çalışsın.
    from app.config import get_settings
    from app.face_service import Thresholds
    from app.models import load_models

    threshold = Thresholds.from_config(get_settings().thresholds).liveness_threshold
    print(f"{len(samples)} görüntü, eşik {threshold}; skorlanıyor…", file=sys.stderr)
    models = load_models(args.model_dir)
    counts = score_all(models, args.root, samples, threshold, args.out,
                       log=lambda m: print(m, file=sys.stderr), coverage=coverage)
    print("Durumlar: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    print(f"CSV: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
