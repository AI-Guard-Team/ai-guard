"""Deney 2 senaryo çizelgesi kuralları (D3, K-54). Kamera ve mikrofon gerektirmez."""

import csv
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import pairwise

import pytest

from deney2 import scenario
from deney2.scenario import EVENT_TYPES, ORDERS, Event, build, validate

REPO_ROOT = scenario.DIR.parent.parent


@pytest.mark.parametrize("order", ORDERS)
def test_generated_schedule_follows_rules(order):
    assert validate(build(order)) == []


def test_rule_values_match_decisions():
    assert scenario.TOTAL_SEC == 420  # 7 dk senaryolu
    assert scenario.CLEAN_TOTAL_SEC == 300  # 5 dk temiz
    assert scenario.MIN_GAP_SEC == 20
    assert scenario.REPEATS == 2
    assert scenario.DURATION_SEC == {"FACE_MISSING": 8, "MULTIPLE_FACES": 8, "GAZE_AWAY": 10, "PHONE": 8,
                                     "SPEECH": 8, "SPEECH_WHISPER": 8}
    # GAZE_AWAY art arda 5 ölçüm istiyor (saniyede 1 kare); tepki gecikmesine rağmen pay kalsın.
    assert scenario.DURATION_SEC["GAZE_AWAY"] >= 5 + 3


@pytest.mark.parametrize("order", ORDERS)
def test_each_type_twice_with_clean_lead_gaps_and_tail(order):
    events = build(order)
    assert Counter(e.event_type for e in events) == {t: 2 for t in EVENT_TYPES}
    assert events[0].start_sec >= 20
    assert scenario.TOTAL_SEC - events[-1].end_sec >= 20
    assert min(b.start_sec - a.end_sec for a, b in pairwise(events)) >= 20
    assert all(b.event_type != a.event_type for a, b in pairwise(events))
    assert events[-1].end_sec <= scenario.TOTAL_SEC


def test_b_is_reverse_of_a_and_positions_are_balanced():
    a, b = build("A"), build("B")
    assert [e.event_type for e in b] == [e.event_type for e in reversed(a)]
    assert [e.instruction for e in b] == [e.instruction for e in reversed(a)]
    positions = defaultdict(list)
    for events in (a, b):
        for i, e in enumerate(events, start=1):
            positions[e.event_type].append(i)
    assert {t: sum(p) / len(p) for t, p in positions.items()} == {t: 6.5 for t in EVENT_TYPES}


def test_gaze_repeats_measure_yaw_and_pitch():
    texts = [e.instruction for e in build("A") if e.event_type == "GAZE_AWAY"]
    assert any("yana" in t for t in texts) and any("aşağı" in t for t in texts)
    assert any("45 derece" in t for t in texts)


def test_speech_and_whisper_use_different_sentences():
    texts = [e.instruction for e in build("A") if e.event_type in ("SPEECH", "SPEECH_WHISPER")]
    assert len(set(texts)) == 4
    assert all("fısılda" in e.instruction for e in build("A") if e.event_type == "SPEECH_WHISPER")


def test_event_names_are_the_contract_names():
    contracts = (REPO_ROOT / "docs" / "contracts.md").read_text(encoding="utf-8")
    for name in scenario.SYSTEM_EVENT_TYPES:
        assert f"`{name}`" in contracts
    assert scenario.WHISPER not in contracts  # sistemde olay türü değil, yalnızca senaryo etiketi


@pytest.mark.parametrize("order", ORDERS)
def test_committed_csv_equals_generated(order):
    path = scenario.csv_path(order)
    assert path.read_bytes() == scenario.to_csv_text(build(order)).encode("utf-8"), (
        f"{path.name} elle değişmiş ya da kurallar değişmiş: python -m deney2.scenario")


@pytest.mark.parametrize("order", ORDERS)
def test_committed_csv_format(order):
    raw = scenario.csv_path(order).read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and b"\r\n" not in raw
    with scenario.csv_path(order).open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    assert tuple(rows[0]) == ("event_type", "start_sec", "end_sec", "instruction")
    assert len(rows) == 13
    for event_type, start, end, instruction in rows[1:]:
        assert event_type in EVENT_TYPES
        assert start.isdigit() and end.isdigit() and int(start) < int(end)
        assert instruction.strip()
    assert scenario.load(order) == build(order)


def test_load_rejects_unknown_order():
    with pytest.raises(ValueError):
        build("C")


# --- doğrulayıcı kural ihlallerini yakalıyor ---

def _a():
    return build("A")


def test_validate_short_gap():
    events = _a()
    events[1] = replace(events[1], start_sec=events[0].end_sec + 19, end_sec=events[0].end_sec + 27)
    assert any("20 sn'den kısa" in e for e in validate(events))


def test_validate_wrong_count_and_halves():
    errors = validate(_a()[:-1])
    assert any("GAZE_AWAY 1 kez" in e for e in errors)


def test_validate_adjacent_same_type():
    events = _a()
    events[1] = replace(events[1], event_type=events[0].event_type)
    assert any("art arda" in e for e in validate(events))


def test_validate_duration():
    events = _a()
    events[2] = replace(events[2], end_sec=events[2].start_sec + 8)  # GAZE_AWAY 10 olmalı
    assert any("süre 8" in e for e in validate(events))


def test_validate_lead_and_tail():
    events = _a()
    events[0] = replace(events[0], start_sec=10, end_sec=18)
    assert any("İlk olay" in e for e in validate(events))
    assert any("Son olay" in e for e in validate(_a(), total_sec=400))


def test_validate_unknown_type_and_empty_instruction():
    events = _a()
    events[0] = Event("TALKING", 30, 38, " ")
    errors = validate(events)
    assert any("Tanınmayan" in e for e in errors)
    assert any("yönerge boş" in e for e in errors)
