"""Deney 2 ikinci etiketleme karşılaştırma aracı (E7, K-57). Kayıt gerektirmez; etiket dosyaları geçici klasörde."""

import pytest

from deney2 import compare_labels as cl
from deney2.compare_labels import Label, LabelError

HEADER = "session_id,event_type,start_sec,end_sec\n"
SID = "P07_senaryolu_A"


def write(tmp_path, name, rows, header=HEADER):
    path = tmp_path / name
    path.write_text(header + "".join(f"{r}\n" for r in rows), encoding="utf-8")
    return path


def pair(tmp_path, rows_1, rows_2, sid=SID):
    return (write(tmp_path, f"{sid}_etiket_1.csv", [f"{sid},{r}" for r in rows_1]),
            write(tmp_path, f"{sid}_etiket_2.csv", [f"{sid},{r}" for r in rows_2]))


# ---------- Dosya doğrulama ----------

def test_reads_valid_file(tmp_path):
    path = write(tmp_path, f"{SID}_etiket_1.csv", [f"{SID},FACE_MISSING,30.9,38.6", f"{SID},SPEECH,63.2,69.8"])
    sid, labels = cl.read_labels(path)
    assert sid == SID
    assert labels == [Label("FACE_MISSING", 30.9, 38.6), Label("SPEECH", 63.2, 69.8)]


def test_header_only_file_is_valid_when_session_known(tmp_path):
    path = write(tmp_path, "P08_temiz_etiket_2.csv", [])
    assert cl.read_labels(path, "P08_temiz") == ("P08_temiz", [])


@pytest.mark.parametrize(("rows", "header", "message"), [
    ([], "", "boş"),
    ([f"{SID};SPEECH;1;2"], "session_id;event_type;start_sec;end_sec\n", "noktalı virgül"),
    ([f"{SID},SPEECH,1,2"], "oturum,tur,bas,bit\n", "başlık"),
    ([f"{SID},TAB_BLUR,1,2"], HEADER, "olay türü"),
    ([f"{SID},SPEECH,5,3"], HEADER, "başlangıç < bitiş"),
    ([f"{SID},SPEECH,1,2,5"], HEADER, "sütun"),
    ([f"{SID},SPEECH,abc,2"], HEADER, "sayı değil"),
    ([f"{SID},SPEECH,400,430"], HEADER, "oturum 420"),
    ([f"{SID},SPEECH,50,55", f"{SID},PHONE,10,12"], HEADER, "sıralı değil"),
    ([f"{SID},SPEECH,1,2", "P09_senaryolu_A,PHONE,10,12"], HEADER, "dosyadaki oturum"),
    (["Ayse_senaryolu_A,SPEECH,1,2"], HEADER, "session_id"),
])
def test_rejects_invalid_file(tmp_path, rows, header, message):
    path = write(tmp_path, "etiket.csv", rows, header)
    with pytest.raises(LabelError, match=message):
        cl.read_labels(path)


def test_clean_session_is_300_seconds(tmp_path):
    path = write(tmp_path, "P08_temiz_etiket_1.csv", ["P08_temiz,SPEECH,310,312"])
    with pytest.raises(LabelError, match="oturum 300"):
        cl.read_labels(path)


def test_file_name_and_rows_must_agree(tmp_path):
    path = write(tmp_path, f"{SID}_etiket_1.csv", ["P09_senaryolu_A,SPEECH,1,2"])
    with pytest.raises(LabelError, match="P07_senaryolu_A"):
        cl.read_labels(path, cl._session_from_name(path))


# ---------- Eşleştirme ----------

def test_overlap_uses_two_second_tolerance():
    a = Label("PHONE", 160, 168)
    assert cl.overlaps(a, Label("PHONE", 169.5, 172))      # 1,5 sn sonra başlıyor: tolerans içinde
    assert not cl.overlaps(a, Label("PHONE", 170.5, 172))  # 2,5 sn sonra: ayrı olay


def test_identical_files_agree_fully(tmp_path):
    rows = ["FACE_MISSING,30.9,38.6", "SPEECH,63.2,69.8", "GAZE_AWAY,95.1,104.3"]
    result = cl.compare_files(*pair(tmp_path, rows, rows))
    assert result.disagreements == 0
    assert result.by_type["SPEECH"].agreement == 1
    assert result.by_type["SPEECH"].kappa == pytest.approx(1)
    assert result.by_type["PHONE"].agreement is None  # iki kişi de etiketlememiş: tanımsız
    assert result.by_type["PHONE"].kappa is None


def test_small_boundary_difference_is_agreement(tmp_path):
    result = cl.compare_files(*pair(tmp_path, ["SPEECH,63.2,69.8"], ["SPEECH,63.9,70.5"]))
    r = result.by_type["SPEECH"]
    assert len(r.matches) == 1 and r.matches[0].boundary_ok
    assert r.matches[0].start_diff == pytest.approx(0.7)
    assert result.disagreements == 0
    assert 0.8 < r.kappa < 1


def test_large_boundary_difference_is_listed(tmp_path):
    result = cl.compare_files(*pair(tmp_path, ["GAZE_AWAY,95.0,104.0"], ["GAZE_AWAY,95.2,100.5"]))
    r = result.by_type["GAZE_AWAY"]
    assert len(r.matches) == 1 and not r.matches[0].boundary_ok
    assert result.disagreements == 1
    lines = cl.disagreement_lines(result)
    assert len(lines) == 1 and "sınır farkı" in lines[0] and "bitiş -3.5 sn" in lines[0]


def test_missing_and_extra_events(tmp_path):
    rows_1 = ["FACE_MISSING,30.9,38.6", "SPEECH,63.2,69.8"]
    rows_2 = ["FACE_MISSING,31.0,38.5", "SPEECH,120.0,123.0", "SPEECH_WHISPER,128.5,136.0"]
    result = cl.compare_files(*pair(tmp_path, rows_1, rows_2))
    speech = result.by_type["SPEECH"]
    assert speech.only_first == [Label("SPEECH", 63.2, 69.8)]
    assert speech.only_second == [Label("SPEECH", 120.0, 123.0)]
    assert speech.agreement == 0
    assert result.by_type["SPEECH_WHISPER"].only_second == [Label("SPEECH_WHISPER", 128.5, 136.0)]
    assert result.by_type["FACE_MISSING"].agreement == 1
    assert result.disagreements == 3
    lines = cl.disagreement_lines(result)
    assert [ln.split()[0] for ln in lines] == ["01:03.2–01:09.8", "02:00.0–02:03.0", "02:08.5–02:16.0"]


def test_types_are_never_matched_across(tmp_path):
    # Fısıltıyı biri SPEECH, diğeri SPEECH_WHISPER etiketlediyse anlaşmazlıktır.
    result = cl.compare_files(*pair(tmp_path, ["SPEECH,128.5,136.0"], ["SPEECH_WHISPER,128.5,136.0"]))
    assert result.disagreements == 2


def test_matching_is_one_to_one_and_prefers_closest(tmp_path):
    # 1. kişi konuşmayı tek satır, 2. kişi duraklamayla iki satır yazmış: biri eşleşir, diğeri listelenir.
    result = cl.compare_files(*pair(tmp_path, ["SPEECH,63.0,70.0"], ["SPEECH,63.1,65.5", "SPEECH,68.0,70.1"]))
    r = result.by_type["SPEECH"]
    assert len(r.matches) == 1
    assert len(r.only_second) == 1
    assert r.agreement == pytest.approx(2 / 3)


def test_files_of_different_sessions_are_rejected(tmp_path):
    p1 = write(tmp_path, "P07_senaryolu_A_etiket_1.csv", [])
    p2 = write(tmp_path, "P09_senaryolu_A_etiket_2.csv", [])
    with pytest.raises(LabelError, match="farklı oturum"):
        cl.compare_files(p1, p2)


# ---------- Kappa ----------

def test_cohen_kappa_known_values():
    assert cl.cohen_kappa(10, 0, 0, 90) == pytest.approx(1)
    assert cl.cohen_kappa(0, 10, 10, 80) == pytest.approx(-1 / 9)
    # Klasik örnek: 20 ikisi de var, 5 + 10 ayrık, 15 ikisi de yok → kappa 0,4
    assert cl.cohen_kappa(20, 5, 10, 15) == pytest.approx(0.4)
    assert cl.cohen_kappa(0, 0, 0, 100) is None


def test_kappa_uses_one_second_slices():
    # Kart E7: 1 sn'lik dilimler. 420 sn'lik oturum 420 dilim.
    assert cl.KAPPA_SLICE_SEC == 1.0
    counts = cl.slice_counts([Label("PHONE", 10, 20)], [Label("PHONE", 15, 25)], 420)
    assert counts == (5, 5, 5, 420 - 15)
    # Dilimin yarısından fazlasını kaplayan etiket o dilimi doldurur: 10,4–12,6 → 10 ve 11; 12,6 dilimin %40'ı.
    a, _ = cl.masks([Label("PHONE", 10.4, 12.6)], [], 420)
    assert [k for k, v in enumerate(a) if v] == [10, 11, 12]


def test_kappa_matches_scikit_learn():
    # Kart E7 hesabın scikit-learn cohen_kappa_score ile yapılmasını istiyor; formül aynı olmalı.
    sklearn_metrics = pytest.importorskip("sklearn.metrics")
    first = [Label("SPEECH", 63.2, 69.8), Label("SPEECH", 200.0, 207.5)]
    second = [Label("SPEECH", 64.0, 71.0), Label("SPEECH", 300.0, 302.0)]
    a, b = cl.masks(first, second, 420)
    assert cl.cohen_kappa(*cl.slice_counts(first, second, 420)) == pytest.approx(sklearn_metrics.cohen_kappa_score(a, b))


# ---------- Klasör ve komut satırı ----------

def test_dir_mode_pairs_files_and_warns_missing(tmp_path, capsys):
    pair(tmp_path, ["SPEECH,63.2,69.8"], ["SPEECH,63.4,69.9"])
    pair(tmp_path, [], ["SPEECH,100,104"], sid="P08_temiz")
    write(tmp_path, "P10_senaryolu_B_etiket_1.csv", [])
    write(tmp_path, "P07_senaryolu_A_zaman.csv", [])  # taslak dosyası yok sayılır
    code = cl.main(["--dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert "== P07_senaryolu_A" in out and "== P08_temiz" in out
    assert "== Toplam (2 oturum)" in out
    assert "yalnızca 2. etiketleyen" in out
    assert "P10_senaryolu_B: 2. etiketleyenin dosyası yok" in out


def test_cli_returns_2_on_invalid_file(tmp_path, capsys):
    p1 = write(tmp_path, f"{SID}_etiket_1.csv", [f"{SID},SPEECH,1,2"])
    p2 = write(tmp_path, f"{SID}_etiket_2.csv", [f"{SID};SPEECH;1;2"], "session_id;event_type;start_sec;end_sec\n")
    assert cl.main([str(p1), str(p2)]) == 2
    assert "noktalı virgül" in capsys.readouterr().out


def test_cli_reports_full_agreement(tmp_path, capsys):
    assert cl.main([str(p) for p in pair(tmp_path, ["PHONE,160.5,168.2"], ["PHONE,160.7,168.0"])]) == 0
    out = capsys.readouterr().out
    assert "Uyuşmayan yer yok" in out
    assert "PHONE" in out
