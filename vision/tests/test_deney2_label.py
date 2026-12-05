"""Deney 2 etiketleme aracı (D7, E7): kamera, hoparlör ve ekran gerektirmeyen kısımlar."""

import random
from fractions import Fraction

import av
import numpy as np
import pytest

from deney2 import compare_labels, scenario
from deney2 import label_session as ls
from deney2.compare_labels import Label, LabelError
from deney2.record_session import MediaWriter, UsageError

SID = "P07_senaryolu_A"
RATE = 16000


# ---------- sentetik kayıt ----------

def _encode_id(i: int) -> np.ndarray:
    """Kare numarası üç bloğun gri düzeyinde (16 düzey); geri kalan sabit doku (sahne kesmesi olmasın)."""
    rng = np.random.default_rng(0)
    image = np.repeat(rng.integers(60, 120, (480, 640, 1), dtype=np.uint8), 3, axis=2)
    for b, digit in enumerate((i // 256 % 16, i // 16 % 16, i % 16)):
        image[200:280, 100 + b * 160:180 + b * 160] = digit * 16 + 8
    return image


def _decode_id(rgb: np.ndarray) -> int:
    digits = [round(float(rgb[220:260, 120 + b * 160:160 + b * 160].mean() - 8) / 16) for b in range(3)]
    return digits[0] * 256 + digits[1] * 16 + digits[2]


def make_video(path, times, audio_start=0.0, tones=(), duration=None):
    """times: kare zamanları (sn). tones: (başlangıç, bitiş) aralıklarında 1 kHz ton, geri kalanı sessiz."""
    writer = MediaWriter(path)
    writer.add_video(640, 480)
    writer.add_audio(RATE, "mono")
    end = duration if duration is not None else times[-1] + 1 / 30
    t = np.arange(round((end - audio_start) * RATE)) / RATE + audio_start
    signal = np.zeros_like(t)
    for a, b in tones:
        on = (t >= a) & (t < b)
        signal[on] = 0.5 * np.sin(2 * np.pi * 1000 * t[on])
    pcm = (signal * 32767).astype(np.int16)
    chunk = 1024
    audio_pos = 0
    for i, ft in enumerate(times):
        while audio_pos < len(pcm) and audio_start + audio_pos / RATE <= ft:
            block = pcm[audio_pos:audio_pos + chunk]
            writer.write_audio(av.AudioFrame.from_ndarray(block[None, :], format="s16", layout="mono"),
                               audio_start + audio_pos / RATE)
            audio_pos += chunk
        writer.write_video(av.VideoFrame.from_ndarray(_encode_id(i), format="rgb24"), ft)
    while audio_pos < len(pcm):
        block = pcm[audio_pos:audio_pos + chunk]
        writer.write_audio(av.AudioFrame.from_ndarray(block[None, :], format="s16", layout="mono"),
                           audio_start + audio_pos / RATE)
        audio_pos += chunk
    writer.close()


def vfr_times(n=420):
    """30 fps, araya iki düşen kare ve hafif titreşim (değişken kare hızı)."""
    rng = random.Random(1)
    times, t = [], 0.0
    for i in range(n):
        times.append(round(t, 3))
        t += 1 / 30 + rng.uniform(-0.004, 0.004) + (2 / 30 if i in (100, 300) else 0)
    return times


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = tmp_path_factory.mktemp("label") / f"{SID}.mkv"
    times = vfr_times()
    make_video(path, times, tones=[(2.0, 3.0)])
    return path, times


# ---------- zaman ↔ kare ----------

def test_index_lists_every_frame_time(video):
    path, times = video
    index = ls.FrameIndex.build(path)
    assert len(index) == len(times)
    assert index.times == pytest.approx(times, abs=1e-3)
    assert index.key_pts[0] == index.pts[0]
    assert len(index.key_pts) >= 2, "testin anahtar kare sınırını geçmesi için en az iki anahtar kare gerekli"


def test_frame_at_is_last_frame_not_after_t(video):
    path, times = video
    index = ls.FrameIndex.build(path)
    assert index.frame_at(-1.0) == 0
    assert index.frame_at(0.0) == 0
    for i in (1, 50, 101, 102, 250, len(times) - 1):
        assert index.frame_at(times[i]) == i
        assert index.frame_at(times[i] - 0.002) == i - 1
        assert index.time_of(i) == pytest.approx(times[i], abs=1e-3)
    # Düşen karenin boşluğunda önceki kare ekranda kalır (fps × t ile bulunamaz).
    gap_mid = (times[100] + times[101]) / 2
    assert index.frame_at(gap_mid) == 100
    assert index.frame_at(times[-1] + 5) == len(times) - 1


def test_frame_index_on_constant_rate():
    index = ls.FrameIndex(tuple(range(0, 3000, 100)), (0, 1500), Fraction(1, 1000))
    assert index.frame_at(0.25) == 2
    assert index.keyframe_before(14) == 0
    assert index.keyframe_before(15) == 1500
    assert index.keyframe_before(29) == 1500
    assert index.duration == pytest.approx(3.0)


# ---------- doğru kareye atlama ----------

def test_reader_returns_exact_frame_in_any_order(video):
    path, times = video
    reader = ls.FrameReader(path)
    try:
        order = list(range(len(times)))
        random.Random(2).shuffle(order)
        for i in order[:60]:
            assert _decode_id(reader.rgb(i)) == i
        assert reader.seeks > 0
    finally:
        reader.close()


def test_reader_steps_forward_backward_and_across_keyframes(video):
    path, times = video
    reader = ls.FrameReader(path)
    try:
        index = reader.index
        key_frame = index.pts.index(index.key_pts[1])
        targets = [0, 1, 2, key_frame - 1, key_frame, key_frame + 1, key_frame - 3, 5, len(times) - 1,
                   len(times) - 4, key_frame + 30, 0]
        for i in targets:
            assert _decode_id(reader.rgb(i)) == i, f"kare {i}"
        # Sıralı oynatmada yeniden atlama yalnızca anahtar kare geçişlerinde.
        reader2 = ls.FrameReader(path)
        for i in range(len(times)):
            assert _decode_id(reader2.rgb(i)) == i
        assert reader2.seeks <= len(index.key_pts)
        reader2.close()
    finally:
        reader.close()


def test_reader_size_and_ppm(video):
    path, _ = video
    reader = ls.FrameReader(path)
    try:
        rgb = reader.rgb(10)
        assert rgb.shape == (480, 640, 3)
        data = ls.ppm_bytes(rgb)
        assert data.startswith(b"P6 640 480 255\n")
        assert len(data) == len(b"P6 640 480 255\n") + 640 * 480 * 3
    finally:
        reader.close()


# ---------- ses ----------

def test_audio_energy_peaks_at_tone(video):
    path, _ = video
    track = ls.AudioTrack.load(path)
    assert track is not None and track.rate == RATE
    energy = track.energy_db()
    w = ls.ENERGY_WINDOW_SEC
    assert energy[int(2.5 / w)] > -10
    assert energy[int(1.0 / w)] == ls.ENERGY_FLOOR_DB
    on = np.flatnonzero(energy > -30) * w
    assert on.min() == pytest.approx(2.0, abs=0.03)
    assert on.max() == pytest.approx(3.0 - w, abs=0.03)


def test_audio_starting_late_is_aligned_to_media_time(tmp_path):
    path = tmp_path / "P09_temiz.mkv"
    make_video(path, [i / 30 for i in range(120)], audio_start=0.5, tones=[(2.0, 2.5)])
    track = ls.AudioTrack.load(path)
    on = np.flatnonzero(track.energy_db() > -30) * ls.ENERGY_WINDOW_SEC
    assert on.min() == pytest.approx(2.0, abs=0.03)
    assert np.all(track.samples[:int(0.45 * RATE)] == 0)


def test_frame_to_mono_handles_float_and_planar():
    stereo = np.array([[0.5, -0.5], [0.5, 0.5]], dtype=np.float32)   # (kanal, örnek)
    frame = av.AudioFrame.from_ndarray(stereo, format="fltp", layout="stereo")
    assert ls._frame_to_mono(frame) == pytest.approx([0.5, 0.0])
    packed = np.array([[16384, 0, -16384, 0]], dtype=np.int16)        # L R L R
    frame = av.AudioFrame.from_ndarray(packed, format="s16", layout="stereo")
    assert ls._frame_to_mono(frame) == pytest.approx([0.25, -0.25])


# ---------- dosyalar ----------

@pytest.fixture
def folder(tmp_path):
    (tmp_path / f"{SID}.mkv").write_bytes(b"")
    return tmp_path


def test_session_files_names(folder):
    f = ls.session_files(folder / f"{SID}.mkv", 2)
    assert f.session_id == SID
    assert f.labels.name == f"{SID}_etiket_2.csv"
    assert f.notes.name == f"{SID}_etiket_2_notlar.txt"
    assert f.draft.name == f"{SID}_zaman.csv"
    out = folder / "ayar" / "K2"
    out.mkdir(parents=True)
    f = ls.session_files(folder / f"{SID}.mkv", 1, out)
    assert f.labels == out.resolve() / f"{SID}_etiket_1.csv"
    assert f.notes == out.resolve() / f"{SID}_etiket_1_notlar.txt"


@pytest.mark.parametrize("name", ["P00_deneme.mkv", "Ayse_senaryolu_A.mkv", f"{SID}.mp4", "P07_senaryolu_C.mkv"])
def test_session_files_rejects_bad_names(tmp_path, name):
    (tmp_path / name).write_bytes(b"")
    with pytest.raises(UsageError):
        ls.session_files(tmp_path / name, 1)


def test_session_files_rejects_missing_video_rater_and_repo_output(folder):
    with pytest.raises(UsageError):
        ls.session_files(folder / "P09_temiz.mkv", 1)
    with pytest.raises(UsageError):
        ls.session_files(folder / f"{SID}.mkv", 3)
    with pytest.raises(UsageError, match="repo"):
        ls.session_files(folder / f"{SID}.mkv", 1, out=ls.REPO_ROOT / "vision")


def test_cli_reports_errors_without_window(tmp_path, capsys):
    assert ls.main([str(tmp_path / "P00_deneme.mkv"), "--rater", "1"]) == 2
    assert "HATA" in capsys.readouterr().err


# ---------- etiketler: düzenleme, kaydetme, doğrulama ----------

def test_mark_start_end_adds_sorted_labels():
    doc = ls.LabelDoc(SID)
    doc.mark_start(63.214, "SPEECH")
    assert doc.pending == ("SPEECH", 63.21)
    doc.mark_end(69.8)
    doc.mark_start(30.9, "FACE_MISSING")
    doc.mark_end(38.6)
    assert doc.labels == [Label("FACE_MISSING", 30.9, 38.6), Label("SPEECH", 63.21, 69.8)]
    assert doc.pending is None and doc.selected is None and doc.dirty


def test_end_before_start_and_end_without_start_are_refused():
    doc = ls.LabelDoc(SID)
    with pytest.raises(ValueError, match="S ile"):
        doc.mark_end(10)
    doc.mark_start(10, "PHONE")
    with pytest.raises(ValueError, match="sonra"):
        doc.mark_end(10)
    assert doc.pending == ("PHONE", 10) and doc.labels == []


def test_selected_label_boundaries_move_and_delete():
    doc = ls.LabelDoc(SID, [Label("PHONE", 160.5, 168.2), Label("SPEECH", 62.0, 70.0)])
    doc._set(doc.labels)
    doc.select(1)                       # PHONE (sıralı listede ikinci)
    doc.mark_start(161.0, "SPEECH")     # tür seçimi seçili etiketi değiştirmez
    doc.mark_end(167.9)
    assert doc.labels[1] == Label("PHONE", 161.0, 167.9) and doc.selected == 1
    with pytest.raises(ValueError):
        doc.mark_start(170, "PHONE")    # bitişten sonra başlangıç olmaz
    with pytest.raises(ValueError):
        doc.mark_end(160, )             # başlangıçtan önce bitiş olmaz
    assert doc.labels[1] == Label("PHONE", 161.0, 167.9)


def test_selection_follows_label_when_order_changes():
    doc = ls.LabelDoc(SID, [Label("SPEECH", 10, 20), Label("PHONE", 30, 40)])
    doc.select(0)
    doc.mark_end(50)
    doc.mark_start(35, "PHONE")
    assert doc.labels == [Label("PHONE", 30, 40), Label("SPEECH", 35, 50)]
    assert doc.labels[doc.selected] == Label("SPEECH", 35, 50)
    assert doc.delete_selected().startswith("Silindi")
    assert doc.labels == [Label("PHONE", 30, 40)] and doc.selected is None


def test_delete_without_selection():
    doc = ls.LabelDoc(SID)
    with pytest.raises(ValueError):
        doc.delete_selected()
    doc.mark_start(5, "SPEECH")
    doc.set_pending_type("SPEECH_WHISPER")
    assert doc.pending == ("SPEECH_WHISPER", 5)
    doc.delete_selected()
    assert doc.pending is None


def test_save_writes_file_compare_labels_accepts(tmp_path):
    doc = ls.LabelDoc(SID)
    for t, a, b in (("SPEECH", 63.2, 69.8), ("FACE_MISSING", 30.9, 38.6), ("GAZE_AWAY", 95.1, 104.9)):
        doc.mark_start(a, t)
        doc.mark_end(b)
    path = tmp_path / f"{SID}_etiket_1.csv"
    doc.save(path)
    assert not doc.dirty
    text = path.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "session_id,event_type,start_sec,end_sec"
    assert text.splitlines()[1] == f"{SID},FACE_MISSING,30.90,38.60"
    assert ";" not in text and not list(tmp_path.glob("*.tmp"))
    second = tmp_path / f"{SID}_etiket_2.csv"
    doc.save(second)
    result = compare_labels.compare_files(path, second)
    assert result.disagreements == 0


def test_empty_session_saves_header_only(tmp_path):
    doc = ls.LabelDoc("P08_temiz")
    path = tmp_path / "P08_temiz_etiket_1.csv"
    doc.save(path)
    assert path.read_text(encoding="utf-8") == "session_id,event_type,start_sec,end_sec\n"
    assert compare_labels.read_labels(path, "P08_temiz") == ("P08_temiz", [])


def test_invalid_save_is_refused_and_old_file_kept(tmp_path):
    path = tmp_path / "P08_temiz_etiket_1.csv"
    path.write_text("session_id,event_type,start_sec,end_sec\nP08_temiz,SPEECH,10.00,12.00\n", encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    doc = ls.LabelDoc("P08_temiz", [Label("SPEECH", 290.0, 310.0)])   # temiz oturum 300 sn
    with pytest.raises(LabelError, match="300"):
        doc.save(path)
    assert path.read_text(encoding="utf-8") == before
    assert not list(tmp_path.glob("*.tmp"))
    doc = ls.LabelDoc("P08_temiz")
    doc.mark_start(5, "SPEECH")
    with pytest.raises(LabelError, match="Yarım"):
        doc.save(path)
    assert path.read_text(encoding="utf-8") == before


def test_save_uses_compare_labels_validation(tmp_path, monkeypatch):
    calls = []
    real = compare_labels.read_labels

    def spy(path, expected_session=None):
        calls.append(expected_session)
        return real(path, expected_session)

    monkeypatch.setattr(ls, "read_labels", spy)
    ls.LabelDoc(SID, [Label("PHONE", 1, 2)]).save(tmp_path / f"{SID}_etiket_1.csv")
    assert calls == [SID]


# ---------- taslak, gezinti, notlar, devam ----------

def write_draft(folder, sid=SID, order="A", rows=None):
    events = scenario.build(order) if rows is None else rows
    lines = ["session_id,event_type,start_sec,end_sec"]
    lines += [f"{sid},{e.event_type},{e.start_sec + 0.13:.2f},{e.end_sec + 0.13:.2f}" for e in events]
    (folder / f"{sid}_zaman.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return events


def test_draft_has_instructions_and_target_three_seconds_before(folder):
    write_draft(folder)
    draft = ls.load_draft(folder / f"{SID}_zaman.csv", SID)
    assert len(draft) == 12
    first = draft[0]
    assert (first.number, first.event_type, first.start_sec) == (1, "FACE_MISSING", 30.13)
    assert first.target_sec == pytest.approx(27.13)
    assert "Kameranın görüş alanından çık" in first.instruction
    assert ls.load_draft(folder / "P08_temiz_zaman.csv", "P08_temiz") == []


def test_draft_from_interrupted_recording_keeps_matching_instructions(folder):
    write_draft(folder, rows=scenario.build("A")[:5])
    draft = ls.load_draft(folder / f"{SID}_zaman.csv", SID)
    assert [d.number for d in draft] == [1, 2, 3, 4, 5]
    assert all(d.instruction for d in draft)


def test_navigation_next_prev_and_bounds():
    events = [ls.DraftEvent(i + 1, t, 30 + 32 * i, 38 + 32 * i, None)
              for i, t in enumerate(("FACE_MISSING", "SPEECH", "GAZE_AWAY"))]
    nav = ls.DraftNav(events)
    assert nav.event is None
    assert nav.next().number == 1
    assert nav.prev().number == 1
    assert nav.next().number == 2
    assert nav.next().number == 3
    assert nav.next().number == 3
    assert nav.prev().number == 2
    assert ls.DraftNav([]).next() is None


def test_covered_uses_type_and_two_second_tolerance():
    ev = ls.DraftEvent(1, "SPEECH", 62.13, 70.13, None)
    assert ls.is_covered(ev, [Label("SPEECH", 63.1, 69.9)])
    assert ls.is_covered(ev, [Label("SPEECH", 71.0, 73.0)])          # 2 sn içinde
    assert not ls.is_covered(ev, [Label("SPEECH", 73.0, 75.0)])
    assert not ls.is_covered(ev, [Label("SPEECH_WHISPER", 63.1, 69.9)])


def test_notes_skip_is_written_once_and_read_back(tmp_path):
    notes = ls.NotesFile(tmp_path / f"{SID}_etiket_1_notlar.txt", SID)
    notes.path.write_text("Elle not: 3. dakikada poster görünüyor.\n", encoding="utf-8")
    ev = ls.DraftEvent(4, "SPEECH_WHISPER", 128.13, 136.13, None)
    assert notes.add_skip(ev, 12) is True
    assert notes.add_skip(ev, 12) is False
    text = notes.path.read_text(encoding="utf-8")
    assert text.startswith("Elle not")
    assert text.count("OLMADI") == 1
    assert f"OLMADI {SID} olay 4/12 SPEECH_WHISPER" in text
    assert notes.skipped() == {4}
    assert ls.NotesFile(notes.path, "P09_senaryolu_A").skipped() == set()


def test_open_session_resumes_at_first_open_event(folder):
    events = write_draft(folder)
    files = ls.session_files(folder / f"{SID}.mkv", 1)
    # 1. ve 2. olay etiketli, 3. olay "olmadı" notunda → 4. olaydan devam.
    files.labels.write_text("session_id,event_type,start_sec,end_sec\n"
                            f"{SID},FACE_MISSING,31.00,38.90\n{SID},SPEECH,63.20,69.80\n", encoding="utf-8")
    session = ls.open_session(files)
    session.notes.add_skip(session.nav.events[2], 12)
    session = ls.open_session(files)
    assert len(session.doc.labels) == 2 and not session.doc.dirty
    assert session.resume_sec() == pytest.approx(events[3].start_sec + 0.13 - 3)
    assert session.nav.event.number == 4


def test_open_session_fresh_and_finished(folder):
    write_draft(folder)
    files = ls.session_files(folder / f"{SID}.mkv", 2)
    session = ls.open_session(files)
    assert session.resume_sec() == pytest.approx(27.13) and session.nav.event.number == 1
    for ev in session.nav.events:
        session.notes.add_skip(ev, 12)
    assert ls.open_session(files).resume_sec() == 0.0


def test_open_session_clean_resumes_after_last_label(tmp_path):
    (tmp_path / "P08_temiz.mkv").write_bytes(b"")
    files = ls.session_files(tmp_path / "P08_temiz.mkv", 1)
    assert ls.open_session(files).resume_sec() == 0.0
    files.labels.write_text("session_id,event_type,start_sec,end_sec\nP08_temiz,SPEECH,120.50,123.00\n",
                            encoding="utf-8")
    session = ls.open_session(files)
    assert not session.scripted
    assert session.resume_sec() == 123.0


def test_open_session_refuses_invalid_existing_file(folder):
    files = ls.session_files(folder / f"{SID}.mkv", 1)
    files.labels.write_text("session_id;event_type;start_sec;end_sec\n", encoding="utf-8")
    with pytest.raises(LabelError, match="noktalı virgül"):
        ls.open_session(files)
    assert files.labels.read_text(encoding="utf-8") == "session_id;event_type;start_sec;end_sec\n"


def test_fmt_time():
    assert ls.fmt_time(94.1) == "01:34.10"
    assert ls.fmt_time(-1) == "00:00.00"
