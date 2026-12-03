"""D6: değerlendirme betiği ile servisin verify kararı gerçek modellerle de aynı ("models" işaretli).

Model dosyaları yoksa atlanır (CI). Yüzlü senaryo AIGUARD_TEST_FACE ile (repo dışı bir fotoğraf) çalışır; fotoğraf
ve birkaç dönüşümü (ayna, küçültme, karartma) iki yoldan da skorlanır.

    pytest -q -m models
"""

import base64
import os
from pathlib import Path

import cv2
import numpy as np
import pytest
from conftest import REAL_MODEL_DIR

from app import face_service
from app.config import get_settings
from app.models import load_models, model_files
from deney1 import score_images as si

missing = [f for f in model_files() if not (REAL_MODEL_DIR / f).is_file()]
pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(bool(missing), reason=f"model dosyaları yok ({REAL_MODEL_DIR}): {', '.join(missing)}"),
]

FACE_PATH = os.environ.get("AIGUARD_TEST_FACE")
needs_face = pytest.mark.skipif(not FACE_PATH or not Path(FACE_PATH).is_file(), reason="AIGUARD_TEST_FACE tanımlı değil")
REF = np.array([1.0] + [0.0] * 511, np.float32)


@pytest.fixture(scope="module")
def real_models():
    return load_models(REAL_MODEL_DIR)


def thresholds():
    return face_service.Thresholds.from_config(get_settings().thresholds)


def png(img) -> bytes:
    ok, data = cv2.imencode(".png", img)
    assert ok
    return data.tobytes()


def assert_same(models, data: bytes):
    th = thresholds()
    ours = si.score_bytes(models, data)
    service = face_service.verify(models, [base64.b64encode(data).decode()], REF, th)
    if ours.status == si.OK:
        assert ours.score == service.liveness_score
        assert (ours.score >= th.liveness_threshold) == (service.reason != "LIVENESS_FAILED")
    else:
        assert service.reason == ours.status and service.liveness_score == 0.0
    return ours


def test_blank_image_no_face_in_both(real_models):
    assert assert_same(real_models, png(np.full((64, 64, 3), 128, np.uint8))).status == si.NO_FACE


@needs_face
def test_face_photo_and_variants_match_service(real_models):
    data = Path(FACE_PATH).read_bytes()
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert assert_same(real_models, data).status == si.OK
    variants = [
        cv2.flip(image, 1),
        cv2.resize(image, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA),
        (image * 0.3).astype(np.uint8),  # düşük ışığa benzer karartma
    ]
    for variant in variants:
        assert_same(real_models, png(variant))
