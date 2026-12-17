"""Deney 2 analiz komutu (D7): oturumların bulunması, etiket kaynağı, raporlar. Ölçüm ve C# aracı sahte; kayıt yok."""

import csv
import json

import pytest

from deney2 import analyze as an
from deney2 import measure, replay
from deney2.record_session import REPO_ROOT, UsageError

HEADER = "session_id,event_type,start_sec,end_sec\n"


def touch(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def labels(root, sid, rows=(), suffix="_etiket_1"):
    return touch(root / f"{sid}{suffix}.csv", HEADER + "".join(f"{sid},{r}\n" for r in rows))


# ---------- oturumların bulunması ----------

def test_only_the_root_folder_itself_is_scanned(tmp_path):
    touch(tmp_path / "P07_senaryolu_A.mkv")
    touch(tmp_path / "P08_temiz.mkv")
    touch(tmp_path / "ayar" / "K1" / "P09_temiz.mkv")      # ayar oturumu kopyası
    touch(tmp_path / "hatali" / "P11_temiz.mkv")           # hatalı kayıt
    touch(tmp_path / "P00_deneme.mkv")                     # deneme kaydı
    touch(tmp_path / "notlar.mkv")
    assert list(an.find_videos(tmp_path)) == ["P07_senaryolu_A", "P08_temiz"]


def test_copies_in_subfolders_do_not_count_as_duplicates(tmp_path):
    touch(tmp_path / "P01_senaryolu_A.mkv")
    touch(tmp_path / "ayar" / "P01_senaryolu_A.mkv")
    touch(tmp_path / "hatali" / "P01_senaryolu_A.mkv")
    assert list(an.find_videos(tmp_path)) == ["P01_senaryolu_A"]


@pytest.mark.parametrize("names", [
    ["P07_temiz.mkv", "p07_temiz.MKV"],                  # büyük/küçük harf duyarlı dosya sisteminde
    ["P07_senaryolu_A.mkv", "P07_senaryolu_a.mkv"],
    ["P07_senaryolu_A.mkv", "P07_senaryolu_B.mkv"],      # aynı gönüllünün iki senaryolu kaydı
])
def test_same_session_twice_is_an_error(tmp_path, names):
    with pytest.raises(an.AnalysisError, match="birden fazla"):
        an.index_videos([tmp_path / n for n in names])


def test_canonical_session_id():
    assert an.canonical_session_id("p07_SENARYOLU_a.mkv") == "P07_senaryolu_A"
    assert an.canonical_session_id("P00_deneme.mkv") is None
    assert an.canonical_session_id("P07_temiz_olcum.jsonl") is None


def test_label_source_priority(tmp_path):
    sid = "P07_temiz"
    assert an.label_source(tmp_path, sid) == (None, "etiketsiz")
    first = labels(tmp_path, sid)
    assert an.label_source(tmp_path, sid) == (first, "etiket_1")
    labels(tmp_path, sid, suffix="_etiket_2")
    assert an.label_source(tmp_path, sid) == (None, "uzlasma")
    final = labels(tmp_path, sid, suffix="_etiket")
    assert an.label_source(tmp_path, sid) == (final, "etiket")


def test_collect_skips_unlabeled_and_lists_them(tmp_path, capsys):
    for sid in ("P07_senaryolu_A", "P08_temiz", "P09_senaryolu_A", "P10_temiz", "P11_senaryolu_A"):
        touch(tmp_path / f"{sid}.mkv")
    labels(tmp_path, "P07_senaryolu_A", ["PHONE,160.2,168.0"])
    labels(tmp_path, "P09_senaryolu_A", ["PHONE,160.2,168.0"])
    labels(tmp_path, "P09_senaryolu_A", suffix="_etiket_2")
    labels(tmp_path, "P10_temiz")
    touch(tmp_path / "P11_senaryolu_A_etiket_1.csv", "session_id;event_type;start_sec;end_sec\n")
    info = an.RunInfo()
    sessions = an.collect(tmp_path, ["P10_temiz", "P99_temiz"], None, info)
    assert [s.session_id for s in sessions] == ["P07_senaryolu_A"]
    assert info.unlabeled == ["P08_temiz"]
    assert info.awaiting_consensus == ["P09_senaryolu_A"]
    assert info.excluded == ["P10_temiz"]
    assert len(info.errors) == 1 and "P11_senaryolu_A" in info.errors[0]
    assert "P99_temiz" in capsys.readouterr().err


# ---------- çıktı yerleri ----------

def test_md_only_to_sonuclar_inside_the_repo(tmp_path):
    assert an.check_md_path(REPO_ROOT / "docs" / "deney2" / "sonuclar.md") == an.REPO_SUMMARY.resolve()
    assert an.check_md_path(tmp_path / "ozet.md") == (tmp_path / "ozet.md").resolve()
    with pytest.raises(UsageError, match="repo içinde"):
        an.check_md_path(REPO_ROOT / "docs" / "deney2" / "baska.md")
    with pytest.raises(UsageError, match="klasörü yok"):
        an.check_md_path(tmp_path / "yok" / "ozet.md")


def test_root_inside_repo_is_refused(capsys):
    assert an.main(["--root", str(REPO_ROOT / "docs")]) == 2
    assert "repo içinde" in capsys.readouterr().err


# ---------- uçtan uca (sahte ölçüm ve sahte C# aracı) ----------

SYSTEM = {
    "P07_senaryolu_A": ["SPEECH,62.5,66.0", "SPEECH,67.0,70.0", "PHONE,163.0,163.0", "FACE_MISSING,250.0,253.0"],
    "P08_temiz": ["SPEECH,100.0,102.0"],
}


@pytest.fixture
def fake_pipeline(monkeypatch):
    def fake_measurements(sessions, rebuild, info, model_dir):
        out = {}
        for s in sessions:
            path = measure.measurement_path(s.video, s.session_id)
            duration = 300.0 if s.session_id.endswith("temiz") else 420.0
            head = {"kind": "header", "version": 1, "sessionId": s.session_id, "durationSec": duration}
            measure.write_measurement(path, head, [])
            out[s.session_id] = path
        return out

    def fake_replay(pairs, runner=None):
        result = {}
        for m, sys_path in pairs:
            sid = m.name.removesuffix("_olcum.jsonl")
            sys_path.write_text(HEADER + "".join(f"{sid},{r}\n" for r in SYSTEM[sid]), encoding="utf-8")
            result[sid] = replay.ReplayOutput(sid, sys_path, {}, {})
        return result

    monkeypatch.setattr(an, "run_measurements", fake_measurements)
    monkeypatch.setattr(replay, "run", fake_replay)


def test_end_to_end_reports(tmp_path, fake_pipeline, capsys):
    root = tmp_path / "deney2"
    for sid in (*SYSTEM, "P09_temiz"):
        touch(root / f"{sid}.mkv")
    touch(root / "ayar" / "P07_senaryolu_A.mkv")
    labels(root, "P07_senaryolu_A", ["SPEECH,62.3,70.1", "PHONE,160.4,168.2", "GAZE_AWAY,320.0,330.0"])
    labels(root, "P08_temiz")
    md = tmp_path / "sonuclar.md"

    code = an.main(["--root", str(root), "--md", str(md), "--exclude-reason", "deneme"])
    out, err = capsys.readouterr()
    assert code == 0, err

    summary = md.read_text(encoding="utf-8")
    assert "P07" not in summary and "P08" not in summary and "P09" not in summary   # toplu tabloda kimlik yok
    assert "| SPEECH recall | > 0,85 | 1,00 |" in summary
    assert "| GAZE_AWAY (≥ 5 sn) recall | > 0,75 | 0,00 |" in summary
    assert "Etiketsiz olduğu için analize girmeyen: 1 oturum" in summary
    assert summary.strip() in out.strip()
    assert "Etiketsiz: P09_temiz" in err

    local = (root / an.LOCAL_REPORT).read_text(encoding="utf-8")
    assert "P07_senaryolu_A" in local and "kaçırıldı" in local and "Etiketsiz: P09_temiz" in local
    with open(root / an.LOCAL_SESSIONS, encoding="utf-8") as f:
        rows = {(r["session_id"], r["event_type"]): r for r in csv.DictReader(f)}
    assert rows[("P07_senaryolu_A", "SPEECH")]["splits"] == "1"          # 2. SPEECH bölümü bölünme
    assert rows[("P07_senaryolu_A", "FACE_MISSING")]["fp"] == "1"
    assert rows[("P08_temiz", "SPEECH")]["fp"] == "1"
    assert (root / "P07_senaryolu_A_sistem.csv").is_file()
    assert not (root / "ayar" / "P07_senaryolu_A_olcum.jsonl").exists()


def test_exclude_for_sensitivity_analysis(tmp_path, fake_pipeline, capsys):
    root = tmp_path / "deney2"
    for sid in SYSTEM:
        touch(root / f"{sid}.mkv")
        labels(root, sid)
    md = tmp_path / "ozet.md"
    assert an.main(["--root", str(root), "--exclude", "P08_temiz", "--exclude-reason", "sürekli başını eğdi",
                    "--md", str(md)]) == 0
    text = md.read_text(encoding="utf-8")
    assert "Hariç tutulan (duyarlılık analizi): 1 oturum. Gerekçe: sürekli başını eğdi" in text
    assert "temiz oturum: 0" in text
    assert "P08" not in text
    capsys.readouterr()


def test_measurement_with_other_settings_is_not_overwritten(tmp_path, monkeypatch):
    video = touch(tmp_path / "P07_temiz.mkv", "video")
    path = measure.measurement_path(video, "P07_temiz")
    measure.write_measurement(path, {"kind": "header", "sessionId": "P07_temiz", "durationSec": 300}, [])
    monkeypatch.setattr(measure, "fingerprint", lambda t, d: {"measureVersion": 1})
    info = an.RunInfo()
    ready = an.run_measurements([an.Session("P07_temiz", video)], rebuild=False, info=info, model_dir=tmp_path)
    assert ready == {}
    assert "--yeniden-olc" in info.errors[0]
    assert json.loads(path.read_text(encoding="utf-8").splitlines()[0])["durationSec"] == 300
