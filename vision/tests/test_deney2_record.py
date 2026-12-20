"""Deney 2 kayıt aracı (D3): kimlik, klasör, rıza akışı, zaman çizelgesi. Kamera, mikrofon ve ekran gerektirmez."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import pytest

from deney2 import record_session as rs
from deney2 import scenario

CONSENT_SAMPLE = "# Aydınlatma metni\n\nSürüm: deney2-riza-v1\n\n**Amaç.** Deney 2 kayıtları.\n"


@pytest.fixture
def consent_file(tmp_path):
    path = tmp_path / "riza.md"
    path.write_text(CONSENT_SAMPLE, encoding="utf-8")
    return path


@pytest.fixture
def out_dir(tmp_path):
    out = tmp_path / "kayitlar"
    out.mkdir()
    return out


def ns(**kw):
    values = {"participant": None, "scenario": None, "session": None, "out": None, "camera": None, "mic": None}
    values.update(kw)
    return argparse.Namespace(**values)


# --- kimlik ---

@pytest.mark.parametrize("value", ["P01", "P07", "P10", "P50", "P99"])
def test_valid_participant(value):
    assert rs.validate_participant(value) == value


@pytest.mark.parametrize("value", ["", "P00", "P1", "P001", "P100", "p01", "Ayşe", "P01 Ayşe", "P01_Ayse",
                                   "Ayşe Yılmaz", "../P01", "P0a", " P01", "P01\n"])
def test_participant_rejects_names_and_bad_formats(value):
    with pytest.raises(rs.UsageError):
        rs.validate_participant(value)


@pytest.mark.parametrize(("pid", "order"), [("P01", "A"), ("P02", "B"), ("P11", "A"), ("P98", "B"), ("P99", "A")])
def test_odd_ids_get_a_even_ids_get_b(pid, order):
    assert rs.expected_scenario(pid) == order


# --- çıktı klasörü ---

def test_output_dir_outside_repo_is_accepted(out_dir):
    assert rs.validate_output_dir(out_dir) == out_dir.resolve()


@pytest.mark.parametrize("inside", [Path("."), Path("deney2"), Path("..") / "docs"])
def test_output_dir_inside_repo_is_rejected(inside, monkeypatch):
    monkeypatch.chdir(rs.VISION_DIR)
    with pytest.raises(rs.UsageError, match="repo içinde"):
        rs.validate_output_dir(inside)


def test_repo_root_itself_is_rejected():
    with pytest.raises(rs.UsageError, match="repo içinde"):
        rs.validate_output_dir(rs.REPO_ROOT)


def test_inside_check_uses_given_root(tmp_path):
    (tmp_path / "alt").mkdir()
    with pytest.raises(rs.UsageError):
        rs.validate_output_dir(tmp_path / "alt", repo_root=tmp_path)
    assert not rs.is_inside(tmp_path.parent, tmp_path)


def test_missing_or_file_output_dir_is_rejected(tmp_path):
    with pytest.raises(rs.UsageError, match="yok"):
        rs.validate_output_dir(tmp_path / "olmayan")
    f = tmp_path / "dosya.txt"
    f.write_text("x")
    with pytest.raises(rs.UsageError, match="yok"):
        rs.validate_output_dir(f)


# --- yapılandırma ---

def test_scripted_config(out_dir, consent_file):
    cfg = rs.make_config(ns(participant="P07", scenario="A", session="senaryolu", out=out_dir),
                         consent_path=consent_file)
    assert cfg.session_id == "P07_senaryolu_A"
    assert cfg.paths.video.name == "P07_senaryolu_A.mkv"
    assert cfg.paths.timeline.name == "P07_senaryolu_A_zaman.csv"
    assert cfg.paths.meta.name == "P07_senaryolu_A_meta.json"
    assert cfg.duration_sec == 420 and len(cfg.events) == 12
    assert list(cfg.events) == scenario.build("A")
    assert cfg.needs_consent and cfg.consent.version == "deney2-riza-v1"
    assert cfg.scenario_sha256 == hashlib.sha256(scenario.csv_path("A").read_bytes()).hexdigest()


def test_scripted_requires_matching_scenario(out_dir, consent_file):
    with pytest.raises(rs.UsageError, match="senaryo A olmalı"):
        rs.make_config(ns(participant="P07", scenario="B", session="senaryolu", out=out_dir),
                       consent_path=consent_file)
    with pytest.raises(rs.UsageError, match="--scenario zorunlu"):
        rs.make_config(ns(participant="P08", session="senaryolu", out=out_dir), consent_path=consent_file)


def test_clean_config(out_dir, consent_file):
    cfg = rs.make_config(ns(participant="P08", session="temiz", out=out_dir), consent_path=consent_file)
    assert cfg.session_id == "P08_temiz" and cfg.events == () and cfg.duration_sec == 300
    assert cfg.needs_consent
    with pytest.raises(rs.UsageError, match="senaryo yok"):
        rs.make_config(ns(participant="P08", scenario="B", session="temiz", out=out_dir), consent_path=consent_file)


def test_trial_config(out_dir):
    cfg = rs.make_config(ns(session="deneme", out=out_dir), consent_path=Path("olmayan.md"))
    assert cfg.participant == "P00" and cfg.session_id == "P00_deneme"
    assert cfg.duration_sec == 30 and not cfg.needs_consent and cfg.consent is None
    assert [(e.start_sec, e.event_type) for e in cfg.events] == [(5, None), (25, None)]
    with pytest.raises(rs.UsageError, match="P00"):
        rs.make_config(ns(participant="P05", session="deneme", out=out_dir))


@pytest.mark.parametrize("kw", [
    {"participant": "P07", "scenario": "A", "session": "senaryolu"},  # --out yok
    {"participant": "P07", "scenario": "A", "out": "x"},               # --session yok
    {"session": "temiz", "out": "x"},                                  # --participant yok
])
def test_required_parameters(kw, out_dir, consent_file):
    if kw.get("out"):
        kw["out"] = out_dir
    with pytest.raises(rs.UsageError, match="zorunlu"):
        rs.make_config(ns(**kw), consent_path=consent_file)


def test_name_is_rejected_before_anything(out_dir, consent_file):
    with pytest.raises(rs.UsageError, match="P01–P99"):
        rs.make_config(ns(participant="Ayşe", session="temiz", out=out_dir), consent_path=consent_file)
    assert list(out_dir.iterdir()) == []


def test_existing_files_are_not_overwritten(out_dir, consent_file):
    (out_dir / "P08_temiz.mkv").write_bytes(b"")
    with pytest.raises(rs.UsageError, match="üzerine yazılmaz"):
        rs.make_config(ns(participant="P08", session="temiz", out=out_dir), consent_path=consent_file)


def test_cli_reports_usage_errors_without_opening_devices(out_dir, monkeypatch, capsys):
    monkeypatch.setattr(rs, "device_spec", lambda *_: pytest.fail("aygıt açılmamalı"))
    code = rs.main(["--participant", "Ayşe", "--session", "temiz", "--out", str(out_dir)])
    assert code == rs.EXIT_USAGE and "P01–P99" in capsys.readouterr().out


# --- rıza metni ---

def test_load_consent(consent_file):
    consent = rs.load_consent(consent_file)
    assert consent.version == "deney2-riza-v1"
    assert consent.sha256 == hashlib.sha256(consent_file.read_bytes()).hexdigest()
    assert "#" not in consent.display_text and "**" not in consent.display_text
    assert "Amaç." in consent.display_text


def test_consent_without_version_is_rejected(tmp_path):
    path = tmp_path / "riza.md"
    path.write_text("# Metin\nsürümsüz\n", encoding="utf-8")
    with pytest.raises(rs.UsageError, match="Sürüm"):
        rs.load_consent(path)


def test_repo_consent_text_has_version():
    consent = rs.load_consent(rs.CONSENT_PATH)
    assert consent.version == "deney2-riza-v1"
    for required in ("Veri sorumlusu", "28 Şubat 2027", "geri", "ekip dışına", "yüz tanıma şablonu",
                     "18 yaşını doldurduğumu beyan ederim."):
        assert required in consent.text


def test_consent_needs_all_three_checkboxes():
    assert len(rs.CONSENT_CHECKBOXES) == 3
    assert "18 yaşını doldurdum." in rs.CONSENT_CHECKBOXES
    assert rs.consent_complete([True, True, True])
    for checked in ([True, True, False], [True, False, True], [False, True, True], [False] * 3, [True, True]):
        assert not rs.consent_complete(checked)


# --- zaman çizelgesi ---

def test_timeline_matches_label_format(tmp_path):
    path = tmp_path / "P07_senaryolu_A_zaman.csv"
    writer = rs.TimelineWriter(path, "P07_senaryolu_A")
    writer.append("FACE_MISSING", 30.04, 38.0)
    writer.append("SPEECH_WHISPER", 128.5, 136.456)
    rows = list(csv.reader(path.open(encoding="utf-8", newline="")))
    assert rows == [["session_id", "event_type", "start_sec", "end_sec"],
                    ["P07_senaryolu_A", "FACE_MISSING", "30.04", "38.00"],
                    ["P07_senaryolu_A", "SPEECH_WHISPER", "128.50", "136.46"]]
    with pytest.raises(FileExistsError):
        rs.TimelineWriter(path, "P07_senaryolu_A")


def _drive(runner, end, step=0.04):
    shown, displays = [], {}
    t = 0.0
    while t <= end + step:
        display, finished = runner.tick(t)
        shown += finished
        displays[round(t, 2)] = display
        t += step
    return shown, displays


def test_schedule_runner_shows_events_on_time():
    events = tuple(scenario.build("A"))
    runner = rs.ScheduleRunner(events, 420)
    shown, displays = _drive(runner, 420)
    assert [s.event for s in shown] == list(events)
    for s in shown:
        assert s.event.start_sec <= s.start_sec < s.event.start_sec + 0.05
        assert s.event.end_sec <= s.end_sec < s.event.end_sec + 0.05
    first = events[0]
    assert displays[round(first.start_sec - 2.0, 2)].phase == "prepare"
    assert displays[round(first.start_sec + 1.0, 2)].phase == "now"
    assert displays[round(first.start_sec + 1.0, 2)].text == first.instruction
    assert displays[round(first.end_sec + 5.0, 2)].phase == "idle"
    assert displays[10.0].phase == "idle"
    assert runner.tick(420.0)[0].phase == "finished"


def test_schedule_runner_handles_a_frozen_screen():
    events = tuple(scenario.build("A"))
    runner = rs.ScheduleRunner(events, 420)
    _, finished = runner.tick(100.0)  # ekran 100 sn donmuş gibi: iki olay aynı anda kapanır
    assert [s.event for s in finished] == list(events[:2])


# --- akış: rıza olmadan kayıt yok ---

class FakeUI:
    def __init__(self, consent=True, start=True):
        self.consent, self.start = consent, start
        self.asked = []

    def ask_consent(self, text, version):
        self.asked.append(version)
        return self.consent

    def wait_start(self, cfg):
        return self.start

    def run_session(self, cfg, recorder, runner, on_shown):
        recorder.start()
        t = 0.0
        while t <= cfg.duration_sec:
            for s in runner.tick(t)[1]:
                on_shown(s)
            t += 0.5
        return True

    def close(self):
        pass


class FakeRecorder:
    error = None

    def start(self):
        self.started = True

    def media_now(self):
        return 0.0

    def stop(self):
        return {"video": {"width": 640, "height": 480, "frames": 0}, "audio": {"samples": 0}}


class Calls:
    def __init__(self):
        self.writers, self.recorders = [], []

    def make_writer(self, path):
        self.writers.append(path)
        return object()

    def make_recorder(self, cfg, writer):
        self.recorders.append(writer)
        return FakeRecorder()


def _scripted(out_dir, consent_file, pid="P07", order="A"):
    return rs.make_config(ns(participant=pid, scenario=order, session="senaryolu", out=out_dir),
                          consent_path=consent_file)


def test_no_consent_means_no_recording_and_no_files(out_dir, consent_file):
    calls, ui = Calls(), FakeUI(consent=False)
    code = rs.run(_scripted(out_dir, consent_file), ui, calls.make_recorder, calls.make_writer)
    assert code == rs.EXIT_NO_CONSENT
    assert ui.asked == ["deney2-riza-v1"]
    assert calls.writers == [] and calls.recorders == []
    assert list(out_dir.iterdir()) == []


def test_cancel_before_start_writes_nothing(out_dir, consent_file):
    calls = Calls()
    code = rs.run(_scripted(out_dir, consent_file), FakeUI(start=False), calls.make_recorder, calls.make_writer)
    assert code == rs.EXIT_ABORTED and calls.recorders == [] and list(out_dir.iterdir()) == []


def test_consent_is_recorded_without_name(out_dir, consent_file):
    calls = Calls()
    cfg = _scripted(out_dir, consent_file)
    assert rs.run(cfg, FakeUI(), calls.make_recorder, calls.make_writer) == rs.EXIT_OK
    meta = json.loads(cfg.paths.meta.read_text(encoding="utf-8"))
    assert meta["consent"]["textVersion"] == "deney2-riza-v1"
    assert meta["consent"]["textSha256"] == hashlib.sha256(consent_file.read_bytes()).hexdigest()
    assert meta["consent"]["acceptedAtUtc"].endswith("Z")
    assert meta["consent"]["adultConfirmed"] is True
    assert meta["participantId"] == "P07" and meta["completed"] is True
    assert not any(key.lower() in ("name", "ad", "adsoyad", "fullname") for key in meta)
    rows = list(csv.reader(cfg.paths.timeline.open(encoding="utf-8", newline="")))
    assert len(rows) == 13 and {r[0] for r in rows[1:]} == {"P07_senaryolu_A"}
    assert [r[1] for r in rows[1:]] == [e.event_type for e in scenario.build("A")]
    assert len(meta["prompts"]) == 12


def test_trial_skips_consent_and_timeline(out_dir):
    calls, ui = Calls(), FakeUI()
    cfg = rs.make_config(ns(session="deneme", out=out_dir))
    assert rs.run(cfg, ui, calls.make_recorder, calls.make_writer) == rs.EXIT_OK
    assert ui.asked == []
    assert not cfg.paths.timeline.exists()
    meta = json.loads(cfg.paths.meta.read_text(encoding="utf-8"))
    assert meta["consent"] is None and meta["session"] == "deneme"
    assert [p["plannedStartSec"] for p in meta["prompts"]] == [5, 25]


# --- aygıt listesi ---

DSHOW_LIST = (
    '"USB webcam" (video)\n  Alternative name "@device_pnp_\\\\?\\usb#vid_0408"\n'
    '"Intel Virtual Camera" (video)\n  Alternative name "@device_sw_{860BB310}"\n'
    '"Mikrofon (Realtek(R) Audio)" (audio)\n  Alternative name "@device_cm_{33D9}\\wave_{F138}"\n'
    '"Kulakl�k (2- JBL Tune 520BT)" (audio)\n  Alternative name "@device_cm_{33D9}\\wave_{8CD5}"\n'
)
AVF_LIST = ("AVFoundation video devices:\n[0] FaceTime HD Camera\n[1] Capture screen 0\n"
            "AVFoundation audio devices:\n[0] MacBook Air Microphone\n")


def test_parse_dshow_device_list():
    found = rs.parse_device_list(DSHOW_LIST, "dshow")
    assert found["video"][0] == ("USB webcam", "USB webcam")
    assert found["audio"][0] == ("Mikrofon (Realtek(R) Audio)", "Mikrofon (Realtek(R) Audio)")
    assert found["audio"][1][1] == "@device_cm_{33D9}\\wave_{8CD5}"  # bozuk adın yerine alternatif ad


def test_parse_avfoundation_device_list():
    found = rs.parse_device_list(AVF_LIST, "avfoundation")
    assert found["video"] == [("FaceTime HD Camera", "0"), ("Capture screen 0", "1")]
    assert found["audio"] == [("MacBook Air Microphone", "0")]
