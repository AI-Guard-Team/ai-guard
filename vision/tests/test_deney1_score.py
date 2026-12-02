"""D6: görüntü başına canlılık skoru; sahte modellerle ve servisin verify kararıyla eşdeğerlik.

Sahte modeller sonucu görüntüden okur (test_face_service.py'deki gibi):
    piksel (0, 0) = (yüz sayısı, gerçek sınıf olasılığı × 250, kalan olasılığın 0. sınıfa düşen payı × 250)
PNG kayıpsız; görüntü çözme gerçek kodla (app.images.decode_bytes) yapılır.
"""

import base64
import csv
import json

import cv2
import numpy as np
import pytest

from app import face_service
from app.errors import ServiceError
from app.models.face_landmarks import Face, FaceBox, FaceLandmarksResult
from app.models.liveness import LivenessResult
from deney1 import celeba_spoof as cs
from deney1 import score_images as si

E0 = np.array([1.0] + [0.0] * 511, np.float32)
TH = face_service.Thresholds(min_face_px=80, min_sharpness=20.0, match_threshold=0.4, liveness_threshold=0.5)


class FakeFace:
    def __init__(self):
        self.calls = 0

    def predict(self, image):
        self.calls += 1
        face = Face(FaceBox(10, 10, 40, 40), np.zeros((5, 2), np.float32), 0.0, 0.0, 0.0)
        return FaceLandmarksResult(tuple(face for _ in range(int(image[0, 0, 0]))))


class FakeLiveness:
    def __init__(self, override=None):
        self.calls = 0
        self.override = override

    def predict(self, image, box):
        self.calls += 1
        real = int(image[0, 0, 1]) / 250
        share = int(image[0, 0, 2]) / 250
        p = ((1 - real) * share, real, (1 - real) * (1 - share))
        score = real if self.override is None else self.override
        return LivenessResult(score, p)


class FakeEmbedder:
    def predict(self, image, keypoints):
        return E0  # benzerlik 1: verify'ın kararı yalnızca canlılığa bağlı kalsın


def fake_models(override=None):
    from types import SimpleNamespace
    return SimpleNamespace(face=FakeFace(), liveness=FakeLiveness(override), embedder=FakeEmbedder())


def png(faces=1, real=0.9, share=0.5) -> bytes:
    img = np.random.default_rng(0).integers(0, 256, (64, 64, 3), dtype=np.uint8)
    img[0, 0] = (faces, round(real * 250), round(share * 250))
    ok, data = cv2.imencode(".png", img)
    assert ok
    return data.tobytes()


# ---------- durumlar ----------

def test_ok_returns_score_and_probabilities():
    models = fake_models()
    r = si.score_bytes(models, png(real=0.8, share=0.2))
    assert r.status == si.OK and r.face_count == 1
    assert r.score == pytest.approx(0.8)
    assert r.probabilities == pytest.approx((0.04, 0.8, 0.16))


def test_no_face_and_multiple_faces_skip_liveness():
    models = fake_models()
    assert si.score_bytes(models, png(faces=0)) == si.ImageScore(si.NO_FACE, 0)
    assert si.score_bytes(models, png(faces=3)) == si.ImageScore(si.MULTIPLE_FACES, 3)
    assert models.liveness.calls == 0


@pytest.mark.parametrize("data", [b"", b"bu bir goruntu degil", b"\x89PNG\r\n\x1a\n" + b"\x00" * 30])
def test_invalid_image(data):
    models = fake_models()
    assert si.score_bytes(models, data) == si.ImageScore(si.INVALID_IMAGE, 0)
    assert models.face.calls == 0


def test_score_clipped_like_service():
    r = si.score_bytes(fake_models(override=1.0 + 1e-9), png())
    assert r.score == 1.0


# ---------- servisle eşdeğerlik ----------

@pytest.mark.parametrize("faces,real", [
    (0, 0.9), (2, 0.9), (4, 0.1),
    (1, 0.0), (1, 0.2), (1, 0.332), (1, 0.4), (1, 0.496), (1, 0.5), (1, 0.504), (1, 0.9), (1, 1.0),
])
def test_equivalent_to_service_verify(faces, real):
    """Tek karelik verify ile aynı durum, aynı skor ve aynı canlılık kararı (K-29 kuralları 2–7)."""
    data = png(faces=faces, real=real)
    ours = si.score_bytes(fake_models(), data)
    service = face_service.verify(fake_models(), [base64.b64encode(data).decode()], E0, TH)

    if faces == 0:
        assert ours.status == si.NO_FACE and service.reason == "NO_FACE"
    elif faces > 1:
        assert ours.status == si.MULTIPLE_FACES and service.reason == "MULTIPLE_FACES"
    else:
        assert ours.status == si.OK
        assert ours.score == service.liveness_score  # birebir aynı sayı
        assert (ours.score >= TH.liveness_threshold) == (service.reason != "LIVENESS_FAILED")
    assert service.frames_used == (1 if ours.status == si.OK else 0)


def test_equivalent_on_invalid_image():
    data = b"bozuk"
    assert si.score_bytes(fake_models(), data).status == si.INVALID_IMAGE
    with pytest.raises(ServiceError) as e:
        face_service.verify(fake_models(), [base64.b64encode(data).decode()], E0, TH)
    assert e.value.code == "INVALID_IMAGE"


# ---------- CSV ve komut satırı ----------

def make_dataset(root, items):
    """items: (göreli yol, etiket listesi, bayt) → <root>/metas/intra_test/test_label.json ve görüntüler."""
    labels = {}
    for rel, values, data in items:
        path = root.joinpath(*rel.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        labels[rel] = values
    meta = root.joinpath(*cs.LABEL_FILE.parts)
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps(labels), encoding="utf-8")


def lbl(t, light=0):
    return [0] * 40 + [t, light, 1 if t else 0, 0 if t == 0 else 1]


ITEMS = [
    ("Data/test/1/live/a.png", lbl(0), png(real=0.9)),
    ("Data/test/1/spoof/b.png", lbl(1, 1), png(real=0.2)),
    ("Data/test/2/spoof/c.png", lbl(9, 4), png(faces=0)),
    ("Data/test/2/spoof/d.png", lbl(7, 1), b"bozuk"),
]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_score_all_writes_csv(tmp_path):
    root = tmp_path / "celeba"
    make_dataset(root, ITEMS)
    samples = cs.read_labels(root.joinpath(*cs.LABEL_FILE.parts))
    out = tmp_path / "skor.csv"
    counts = si.score_all(fake_models(), root, samples, 0.5, out)
    assert counts == {si.OK: 2, si.NO_FACE: 1, si.MULTIPLE_FACES: 0, si.INVALID_IMAGE: 1}

    rows = read_csv(out)
    assert tuple(rows[0]) == si.COLUMNS
    a, b, c, d = rows
    assert (a["path"], a["live"], a["status"], float(a["score"]), a["threshold"]) == (
        "Data/test/1/live/a.png", "1", "OK", pytest.approx(0.9), "0.5")
    assert (b["spoof_type"], b["illumination"], b["live"]) == ("1", "1", "0")
    assert (c["status"], c["score"], c["p1"]) == ("NO_FACE", "", "")
    assert d["status"] == "INVALID_IMAGE"
    with pytest.raises(FileExistsError):  # üzerine yazılmaz
        si.score_all(fake_models(), root, samples, 0.5, out)


def test_score_keeps_full_precision():
    sample = cs.Sample("x.png", True, 0, 0, 0)
    row = si.csv_row(sample, si.ImageScore(si.OK, 1, 0.49999999999999994, (0.1, 0.49999999999999994, 0.4)), 0.5)
    assert float(row["score"]) < 0.5


def test_main_summary_needs_no_models(tmp_path, capsys):
    root = tmp_path / "celeba"
    make_dataset(root, ITEMS)
    assert si.main(["--root", str(root), "--summary"]) == 0
    assert "Toplam 4 görüntü: canlı 1, sahte 3" in capsys.readouterr().out


def test_main_scores_with_config_threshold(tmp_path, monkeypatch, capsys):
    root = tmp_path / "celeba"
    make_dataset(root, ITEMS)
    monkeypatch.setattr("app.models.load_models", lambda model_dir: fake_models())
    out = tmp_path / "skor.csv"
    assert si.main(["--root", str(root), "--out", str(out)]) == 0
    assert "OK 2, NO_FACE 1, MULTIPLE_FACES 0, INVALID_IMAGE 1" in capsys.readouterr().out
    from app.config import get_settings
    expected = float(get_settings().thresholds["verify"]["liveness_threshold"])
    assert {float(r["threshold"]) for r in read_csv(out)} == {expected}


def test_main_limit(tmp_path, monkeypatch):
    root = tmp_path / "celeba"
    make_dataset(root, ITEMS)
    monkeypatch.setattr("app.models.load_models", lambda model_dir: fake_models())
    out = tmp_path / "skor.csv"
    assert si.main(["--root", str(root), "--out", str(out), "--limit", "2"]) == 0
    assert len(read_csv(out)) == 2


def test_main_refusals(tmp_path):
    root = tmp_path / "celeba"
    make_dataset(root, ITEMS)
    assert si.main(["--root", str(tmp_path / "yok"), "--summary"]) == 2
    assert si.main(["--root", str(root)]) == 2                                          # --out yok
    assert si.main(["--root", str(root), "--out", str(si.VISION_DIR / "skor.csv")]) == 2  # repo içi
    existing = tmp_path / "var.csv"
    existing.write_text("x", encoding="utf-8")
    assert si.main(["--root", str(root), "--out", str(existing)]) == 2
    assert si.main(["--root", str(root), "--out", str(tmp_path / "yok" / "skor.csv")]) == 2


def test_main_missing_image(tmp_path):
    root = tmp_path / "celeba"
    make_dataset(root, ITEMS)
    root.joinpath("Data", "test", "1", "live", "a.png").unlink()
    assert si.main(["--root", str(root), "--out", str(tmp_path / "skor.csv")]) == 2
    assert not (tmp_path / "skor.csv").exists()


def test_main_bad_labels(tmp_path):
    root = tmp_path / "celeba"
    make_dataset(root, ITEMS)
    root.joinpath(*cs.LABEL_FILE.parts).write_text("{bozuk", encoding="utf-8")
    assert si.main(["--root", str(root), "--summary"]) == 2
