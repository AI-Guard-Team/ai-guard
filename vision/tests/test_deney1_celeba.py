"""D6: CelebA-Spoof etiket okuma ve kartın saldırı gruplarıyla eşleştirme; sahte test_label.json ile."""

import json
from pathlib import Path

import pytest

from deney1 import celeba_spoof as cs


def label(spoof_type=0, illumination=0, environment=0, live=None):
    values = [0] * 40 + [spoof_type, illumination, environment, 0]
    values[43] = (0 if spoof_type == 0 else 1) if live is None else live
    return values


LABELS = {
    "Data/test/2/spoof/b.png": label(9, 4, 2),
    "Data/test/1/live/a.png": label(0, 0, 0),
    "Data/test/1/spoof/c.png": label(7, 1, 1),
}


def test_parse_sorted_and_fields():
    samples = cs.parse_labels(LABELS)
    assert [s.path for s in samples] == ["Data/test/1/live/a.png", "Data/test/1/spoof/c.png",
                                         "Data/test/2/spoof/b.png"]
    live, pc, phone = samples
    assert live.live and live.spoof_type == 0 and live.group is None
    assert not pc.live and pc.group == "dizustu" and pc.illumination == cs.NORMAL_LIGHT
    assert phone.group == "telefon" and phone.illumination == cs.LOW_LIGHT and phone.environment == 2


def test_card_groups():
    assert cs.CARD_GROUPS == {"basili": (1, 2, 3), "telefon": (9,), "dizustu": (7,)}
    for t in (1, 2, 3):
        assert cs.GROUP_OF_TYPE[t] == "basili"
    for t in (0, 4, 5, 6, 8, 10):  # canlı, maskeler ve Pad kart dışında
        assert t not in cs.GROUP_OF_TYPE
    assert cs.ILLUMINATIONS[cs.NORMAL_LIGHT] == "Normal" and cs.ILLUMINATIONS[cs.LOW_LIGHT] == "Dark"


def test_live_flag_must_match_spoof_type():
    with pytest.raises(cs.LabelError, match="çelişiyor"):
        cs.parse_labels({"a.png": label(0, live=1)})
    with pytest.raises(cs.LabelError, match="çelişiyor"):
        cs.parse_labels({"a.png": label(3, live=0)})


@pytest.mark.parametrize("data", [
    {},
    [],
    {"a.png": [0] * 43},                       # kısa liste
    {"a.png": label(11)},                      # bilinmeyen tür
    {"a.png": label(1, illumination=5)},       # bilinmeyen ışık
    {"a.png": label(1, environment=3)},        # bilinmeyen ortam
    {"a.png": [0] * 40 + [True, 0, 0, 0]},     # bool sayı değil
    {"a.png": [0] * 40 + [1.0, 0, 0, 1]},      # ondalık
    {"a.png": "0 0 0"},
])
def test_invalid_labels(data):
    with pytest.raises(cs.LabelError):
        cs.parse_labels(data)


@pytest.mark.parametrize("key", ["", "/etc/x.png", "../x.png", "Data/../../x.png", "C:/x.png", "Data\\..\\..\\x"])
def test_unsafe_keys_rejected(key):
    with pytest.raises(cs.LabelError, match="göreli"):
        cs.parse_labels({key: label()})


def test_backslash_key_normalized_and_resolved(tmp_path):
    (sample,) = cs.parse_labels({"Data\\test\\1\\live\\a.png": label()})
    assert sample.path == "Data/test/1/live/a.png"
    assert cs.resolve(tmp_path, sample) == tmp_path / "Data" / "test" / "1" / "live" / "a.png"


def test_read_labels_from_file(tmp_path):
    path = tmp_path / "test_label.json"
    path.write_text(json.dumps(LABELS), encoding="utf-8")
    assert len(cs.read_labels(path)) == 3
    assert Path(*cs.LABEL_FILE.parts) == Path("metas", "intra_test", "test_label.json")


def test_label_summary_counts():
    text = cs.label_summary(cs.parse_labels(LABELS))
    assert "Toplam 3 görüntü: canlı 1, sahte 2" in text
    assert "Phone" in text and "Dark=1" in text and "Normal=1" in text and "Outdoor=1" in text
