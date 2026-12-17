"""Deney 2 analizi (D7): eşleştirme, bölünme, fısıltı, metrikler ve H2. Kayıt gerektirmez; etiketler elle yazılır."""

import pytest
from statsmodels.stats.proportion import proportion_confint

from deney2 import compare_labels as cl
from deney2 import evaluate as ev
from deney2.compare_labels import Label, LabelError

SC = "P07_senaryolu_A"
CLEAN = "P08_temiz"


def L(t, s, e):
    return Label(t, s, e)


def one(labels, system, sid=SC, duration=420, split=ev.MAIN_SPLIT_TYPES):
    return ev.evaluate_session(sid, labels, system, duration, split)


def counts(s, t):
    te = s.by_type[t]
    return len(te.labels), len(te.matched), len(te.missed), len(te.false_alarms), len(te.splits)


# ---------- eşleştirme (compare_labels kuralı) ----------

def test_matching_reuses_compare_labels(monkeypatch):
    calls = []
    original = cl.match_type

    def spy(a, b):
        calls.append((a, b))
        return original(a, b)

    monkeypatch.setattr(ev, "match_type", spy)
    one([L("PHONE", 10, 18)], [L("PHONE", 13, 13)])
    assert calls, "evaluate compare_labels.match_type'ı kullanmalı"


@pytest.mark.parametrize(("system", "matched"), [
    (L("FACE_MISSING", 19.9, 21), True),    # etiketin bitişinden 1,9 sn sonra başlıyor
    (L("FACE_MISSING", 20.0, 21), False),   # tam 2 sn: örtüşme sınırı dahil değil (compare_labels.overlaps)
    (L("FACE_MISSING", 7, 8.1), True),
    (L("FACE_MISSING", 7, 8.0), False),
])
def test_two_second_tolerance(system, matched):
    s = one([L("FACE_MISSING", 10, 18)], [system])
    assert counts(s, "FACE_MISSING")[1] == int(matched)


def test_zero_length_system_event_matches():
    s = one([L("PHONE", 160.4, 168.2)], [L("PHONE", 163, 163)])
    assert counts(s, "PHONE") == (1, 1, 0, 0, 0)


def test_one_to_one():
    # İki etiket, onlarla örtüşen tek sistem olayı: biri kaçırılmış.
    s = one([L("MULTIPLE_FACES", 10, 12), L("MULTIPLE_FACES", 13, 15)], [L("MULTIPLE_FACES", 12, 13)])
    assert counts(s, "MULTIPLE_FACES") == (2, 1, 1, 0, 0)


def test_types_do_not_match_each_other():
    s = one([L("GAZE_AWAY", 94, 104)], [L("FACE_MISSING", 95, 100)])
    assert counts(s, "GAZE_AWAY") == (1, 0, 1, 0, 0)
    assert counts(s, "FACE_MISSING") == (0, 0, 0, 1, 0)


# ---------- bölünme ----------

def test_extra_speech_segments_on_the_same_label_are_not_false_alarms():
    s = one([L("SPEECH", 62, 70)], [L("SPEECH", 62, 65), L("SPEECH", 66.5, 70), L("SPEECH", 200, 203)])
    assert counts(s, "SPEECH") == (1, 1, 0, 1, 1)


def test_split_rule_only_for_speech_in_main_results_and_all_types_in_sensitivity():
    labels = [L("MULTIPLE_FACES", 192, 200)]
    system = [L("MULTIPLE_FACES", 192, 194), L("MULTIPLE_FACES", 196, 200)]
    assert counts(one(labels, system), "MULTIPLE_FACES") == (1, 1, 0, 1, 0)
    assert counts(one(labels, system, split=ev.ALL_SPLIT_TYPES), "MULTIPLE_FACES") == (1, 1, 0, 0, 1)


# ---------- fısıltı ----------

def test_whisper_is_matched_after_speech_and_is_not_a_false_alarm():
    labels = [L("SPEECH", 62, 70), L("SPEECH_WHISPER", 128, 136)]
    system = [L("SPEECH", 62, 70), L("SPEECH", 129, 135)]
    s = one(labels, system)
    assert counts(s, "SPEECH") == (1, 1, 0, 0, 0)
    assert counts(s, "SPEECH_WHISPER") == (1, 1, 0, 0, 0)


def test_speech_label_takes_priority_over_whisper():
    # Fısıltının bir kısmı sesli konuşmaya döndü (yönerge: ayrı SPEECH satırı); tek sistem olayı önce SPEECH'e.
    labels = [L("SPEECH_WHISPER", 128, 132), L("SPEECH", 132, 136)]
    s = one(labels, [L("SPEECH", 131, 136)])
    assert counts(s, "SPEECH")[1] == 1
    assert counts(s, "SPEECH_WHISPER")[1] == 0


def test_whisper_missed_does_not_affect_speech_recall():
    s = one([L("SPEECH", 62, 70), L("SPEECH_WHISPER", 128, 136)], [L("SPEECH", 62, 70)])
    summary = ev.summarize([s])
    assert summary.scenario["SPEECH"].recall == 1.0
    assert summary.scenario["SPEECH_WHISPER"].recall == 0.0
    assert summary.speech_any.labels == 2 and summary.speech_any.tp == 1


def test_extra_speech_on_a_caught_whisper_is_a_split():
    s = one([L("SPEECH_WHISPER", 128, 136)], [L("SPEECH", 128, 131), L("SPEECH", 133, 136)])
    assert counts(s, "SPEECH") == (0, 0, 0, 0, 1)


# ---------- toplam ve metrikler ----------

def test_recall_precision_f1_from_scenario_sessions_only():
    sc = one([L("PHONE", 160, 168), L("PHONE", 256, 264)], [L("PHONE", 163, 163), L("PHONE", 50, 50)])
    clean = one([], [L("PHONE", 10, 10), L("PHONE", 100, 100)], sid=CLEAN, duration=300)
    s = ev.summarize([sc, clean])
    c = s.scenario["PHONE"]
    assert (c.labels, c.tp, c.fn, c.fp) == (2, 1, 1, 1)
    assert c.recall == 0.5 and c.precision == 0.5 and c.f1 == 0.5
    assert s.clean_alarms["PHONE"] == 2


def test_wilson_matches_statsmodels():
    c = ev.Counts(labels=100, tp=88, fp=7)
    assert c.recall_ci == pytest.approx(proportion_confint(88, 100, alpha=0.05, method="wilson"))
    assert c.precision_ci == pytest.approx(proportion_confint(88, 95, alpha=0.05, method="wilson"))


def test_empty_counts_are_undefined():
    c = ev.Counts()
    assert c.recall is None and c.precision is None and c.f1 is None and c.recall_ci is None


@pytest.mark.parametrize(("k", "low", "high"), [
    (0, 0.0, 3.6889),   # bilinen Garwood değerleri
    (1, 0.0253, 5.5716),
    (5, 1.6235, 11.6683),
])
def test_poisson_ci(k, low, high):
    assert ev.poisson_ci(k) == pytest.approx((low, high), abs=1e-4)


def test_false_alarms_per_hour_from_clean_sessions():
    cleans = [one([], [L("SPEECH", 10, 12)] if i == 0 else [], sid=f"P{i + 10:02d}_temiz", duration=300)
              for i in range(12)]                     # 12 × 5 dk = 1 saat
    s = ev.summarize(cleans)
    rate = s.alarm_rate()
    assert s.clean_hours == pytest.approx(1.0)
    assert rate.count == 1 and rate.per_hour == pytest.approx(1.0)
    assert rate.ci == pytest.approx(ev.poisson_ci(1))


def test_labelled_real_event_in_clean_session_is_not_a_false_alarm():
    clean = one([L("SPEECH", 100, 104)], [L("SPEECH", 100, 104)], sid=CLEAN, duration=300)
    s = ev.summarize([clean])
    assert s.clean_alarms["SPEECH"] == 0 and s.clean_real["SPEECH"] == 1
    assert s.scenario["SPEECH"].labels == 0   # recall yalnızca senaryolu oturumlardan


def test_h2_gaze_uses_labels_of_at_least_five_seconds():
    labels = [L("GAZE_AWAY", 94, 104), L("GAZE_AWAY", 384, 388)]   # ikincisi 4 sn (gönüllü erken döndü)
    s = ev.summarize([one(labels, [L("GAZE_AWAY", 95, 100)])])
    assert (s.gaze_h2.labels, s.gaze_h2.tp) == (1, 1)
    assert s.scenario["GAZE_AWAY"].recall == 0.5
    gaze_row = next(r for r in s.h2_rows() if r.name.startswith("GAZE_AWAY"))
    assert gaze_row.value == 1.0 and gaze_row.passed is True


def test_h2_verdicts():
    labels = [L("PHONE", 10 + 30 * i, 18 + 30 * i) for i in range(10)]
    system = [L("PHONE", 13 + 30 * i, 13 + 30 * i) for i in range(9)]   # 9/10 = 0,90 > 0,85
    face_labels = [L("FACE_MISSING", 350, 358)]
    s = ev.summarize([one(labels + face_labels, system)])
    rows = {r.name: r for r in s.h2_rows()}
    assert rows["PHONE recall"].passed is True and rows["PHONE recall"].verdict == "geçti"
    assert rows["FACE_MISSING recall"].passed is False
    assert rows["SPEECH recall"].passed is None and rows["SPEECH recall"].verdict == "değerlendirilemedi"
    assert rows["Temiz oturumlarda yanlış alarm / saat"].passed is None   # temiz oturum yok


def test_h2_false_alarm_threshold_is_strict():
    cleans = [one([], [L("SPEECH", 10, 12), L("SPEECH", 100, 102)] if i == 0 else [], sid=f"P{i + 10:02d}_temiz",
                  duration=300) for i in range(12)]   # 2 / saat: "2'nin altında" değil
    row = ev.summarize(cleans).h2_rows()[-1]
    assert row.value == pytest.approx(2.0) and row.passed is False


def test_cross_type_overlaps():
    labels = [L("GAZE_AWAY", 94, 104), L("PHONE", 160, 168)]
    system = [L("FACE_MISSING", 96, 101), L("PHONE", 161, 161), L("FACE_MISSING", 162, 165)]
    s = ev.summarize([one(labels, system)])
    assert s.cross["GAZE_AWAY"]["FACE_MISSING"] == (1, 1)   # bakış kaçırıldı, yerine yüz kaybı
    assert s.cross["PHONE"]["FACE_MISSING"] == (1, 0)       # telefon yakalandı, yüzü de kapattı


def test_whisper_cross_ignores_speech():
    s = ev.summarize([one([L("SPEECH_WHISPER", 128, 136)], [L("SPEECH", 129, 134)])])
    assert "SPEECH" not in s.cross.get("SPEECH_WHISPER", {})


# ---------- sistem çıktısının okunması ----------

def test_read_labels_allows_zero_length_only_when_asked(tmp_path):
    path = tmp_path / "P07_senaryolu_A_sistem.csv"
    path.write_text("session_id,event_type,start_sec,end_sec\nP07_senaryolu_A,PHONE,163.0,163.0\n", encoding="utf-8")
    assert cl.read_labels(path, SC, allow_zero_length=True)[1] == [L("PHONE", 163.0, 163.0)]
    with pytest.raises(LabelError, match="başlangıç < bitiş"):
        cl.read_labels(path, SC)
