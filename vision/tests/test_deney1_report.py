"""D6: CSV'den APCER/BPCER/ACER, ışık testleri, H1 kararı ve Markdown raporu; sentetik skorlarla."""

import csv
import datetime as dt

import pytest

from deney1 import celeba_spoof as cs
from deney1 import report as rp
from deney1 import score_images as si
from deney1.metrics import Rate

TH = 0.5
NORMAL, DARK = cs.NORMAL_LIGHT, cs.LOW_LIGHT
_counter = iter(range(10**9))


def sample(t, light=0):
    return cs.Sample(f"Data/test/{next(_counter)}.png", t == 0, t, light, 0 if t == 0 else 1)


def ok(score, probs=None):
    probs = probs or (round((1 - score) / 2, 6), score, round((1 - score) / 2, 6))
    return si.ImageScore(si.OK, 1, score, probs)


def batch(t, n, errors, light=0):
    """n görüntü, errors tanesi yanlış sınıflanan (canlıda reddedilen, saldırıda kabul edilen)."""
    out = []
    for i in range(n):
        wrong = i < errors
        live_pred = (not wrong) if t == 0 else wrong
        out.append((sample(t, light), ok(0.9 if live_pred else 0.1)))
    return out


def write(tmp_path, items, name="skor.csv"):
    path = tmp_path / name
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=si.COLUMNS)
        w.writeheader()
        for s, r in items:
            w.writerow(si.csv_row(s, r, TH))
    return path


def rows_of(tmp_path, items):
    return rp.read_rows(write(tmp_path, items))


# ---------- ISO tarzı ve sistem düzeyi ----------

def test_error_rate_iso_vs_system(tmp_path):
    items = [
        (sample(1), ok(0.9)), (sample(1), ok(0.8)), (sample(1), ok(0.1)), (sample(1), si.ImageScore(si.NO_FACE, 0)),
        (sample(0), ok(0.9)), (sample(0), ok(0.9)), (sample(0), ok(0.9)), (sample(0), ok(0.2)),
        (sample(0), si.ImageScore(si.MULTIPLE_FACES, 2)),
    ]
    rows = rows_of(tmp_path, items)
    attacks, lives = [r for r in rows if not r.live], [r for r in rows if r.live]
    assert rp.error_rate(attacks, rp.ISO) == Rate(2, 3)
    assert rp.error_rate(attacks, rp.SYSTEM) == Rate(2, 4)   # yüz yok → saldırı reddedildi (doğru)
    assert rp.error_rate(lives, rp.ISO) == Rate(1, 4)
    assert rp.error_rate(lives, rp.SYSTEM) == Rate(2, 5)     # birden fazla yüz → canlı reddedildi (hata)
    assert rp.failure_rate(rows) == Rate(2, 9)


def test_threshold_boundary_is_live(tmp_path):
    (row,) = rows_of(tmp_path, [(sample(0), ok(0.5))])
    assert rp.classified_live(row, rp.THRESHOLD_RULE)


def test_argmax_rule_differs_in_middle_zone(tmp_path):
    middle = ok(0.4, (0.3, 0.4, 0.3))   # eşik: sahte; argmax: gerçek sınıf
    low = ok(0.35, (0.4, 0.35, 0.25))   # ikisi de sahte
    a, b = rows_of(tmp_path, [(sample(0), middle), (sample(0), low)])
    assert not rp.classified_live(a, rp.THRESHOLD_RULE) and rp.classified_live(a, rp.ARGMAX_RULE)
    assert not rp.classified_live(b, rp.THRESHOLD_RULE) and not rp.classified_live(b, rp.ARGMAX_RULE)


def test_classify_rejects_non_ok_and_unknown(tmp_path):
    a, b = rows_of(tmp_path, [(sample(0), si.ImageScore(si.NO_FACE, 0)), (sample(0), ok(0.9))])
    with pytest.raises(ValueError):
        rp.classified_live(a, rp.THRESHOLD_RULE)
    with pytest.raises(ValueError):
        rp.classified_live(b, "baska")
    with pytest.raises(ValueError):
        rp.error_rate([b], "baska")


# ---------- gruplar, ışık, ACER ----------

def test_summarize_groups_and_acer(tmp_path):
    items = (batch(1, 10, 1) + batch(2, 10, 0) + batch(3, 10, 2)    # basılı 3/30
             + batch(9, 10, 4) + batch(7, 20, 2)                     # telefon 4/10, dizüstü 2/20
             + batch(8, 10, 10) + batch(4, 5, 5)                     # Pad ve maske: ACER'e girmez
             + batch(0, 20, 2))                                      # BPCER 2/20
    s = rp.summarize(rows_of(tmp_path, items), rp.ISO)
    assert s.apcer == {"basili": Rate(3, 30), "telefon": Rate(4, 10), "dizustu": Rate(2, 20)}
    assert s.bpcer == Rate(2, 20)
    assert s.apcer_max == pytest.approx(0.4)
    assert s.acer == pytest.approx((0.4 + 0.1) / 2)
    assert s.pooled_apcer == Rate(9, 60)


def test_light_filter_uses_all_lives_when_unlabeled(tmp_path):
    items = batch(1, 10, 1, NORMAL) + batch(1, 10, 5, DARK) + batch(9, 4, 0, NORMAL) + batch(7, 4, 0, NORMAL) \
        + batch(0, 10, 1)
    rows = rows_of(tmp_path, items)
    s = rp.summarize(rows, rp.ISO, light=NORMAL)
    assert s.apcer["basili"] == Rate(1, 10) and s.bpcer == Rate(1, 10) and s.bpcer_all_lights
    assert rp.light_rates(rows, rp.ISO, (NORMAL, DARK)) == [Rate(1, 18), Rate(5, 10)]


def test_light_filter_on_lives_when_labeled(tmp_path):
    items = batch(0, 10, 1, NORMAL) + batch(0, 10, 6, DARK) + batch(1, 5, 0, NORMAL)
    rows = rows_of(tmp_path, items)
    s = rp.summarize(rows, rp.ISO, light=NORMAL)
    assert s.bpcer == Rate(1, 10) and not s.bpcer_all_lights
    assert rp.light_rates(rows, rp.ISO, (NORMAL, DARK), select=lambda r: r.live) == [Rate(1, 10), Rate(6, 10)]


# ---------- H1 ----------

def h1_items(dark_errors):
    items = []
    for t in (1, 9, 7):
        items += batch(t, 50, 2, NORMAL) + batch(t, 50, dark_errors, DARK)
    return items + batch(0, 100, 4)


def test_h1_confirmed(tmp_path):
    v = rp.h1_verdict(rows_of(tmp_path, h1_items(20)), rp.ISO)
    assert v.acer_normal == pytest.approx((0.04 + 0.04) / 2)
    assert (v.error_normal, v.error_low) == (pytest.approx(6 / 150), pytest.approx(60 / 150))
    assert v.test.significant and v.verdict == "doğrulandı"


def test_h1_rejected_without_low_light_effect(tmp_path):
    v = rp.h1_verdict(rows_of(tmp_path, h1_items(2)), rp.ISO)
    assert v.part1 and v.part2 is False and v.verdict == "doğrulanmadı"


def test_h1_not_evaluable_without_dark(tmp_path):
    items = [x for x in h1_items(2) if x[0].illumination != DARK]
    assert rp.h1_verdict(rows_of(tmp_path, items), rp.ISO).verdict == "değerlendirilemedi"


# ---------- CSV okuma ----------

def test_read_rows_rejects_bad_input(tmp_path):
    good = write(tmp_path, batch(0, 2, 0))
    text = good.read_text(encoding="utf-8")

    bad = tmp_path / "a.csv"
    bad.write_text(text.replace("threshold", "esik"), encoding="utf-8")
    with pytest.raises(ValueError, match="sütun"):
        rp.read_rows(bad)

    bad.write_text(text.replace(",OK,", ",BILINMEYEN,", 1), encoding="utf-8")
    with pytest.raises(ValueError, match="durum"):
        rp.read_rows(bad)

    lines = text.splitlines()
    lines[2] = lines[2].rsplit(",", 1)[0] + ",0.6"
    bad.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="eşik"):
        rp.read_rows(bad)

    bad.write_text(lines[0] + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="satır yok"):
        rp.read_rows(bad)


def test_read_rows_requires_score_for_ok(tmp_path):
    path = write(tmp_path, batch(0, 1, 0))
    lines = path.read_text(encoding="utf-8").splitlines()
    cells = lines[1].split(",")
    cells[7] = ""  # score
    path.write_text(lines[0] + "\n" + ",".join(cells) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="skor eksik"):
        rp.read_rows(path)


# ---------- Markdown ----------

def assert_tables_consistent(text):
    """Her tablonun bütün satırlarında başlıktaki kadar sütun olmalı."""
    block = []
    for line in text.splitlines() + [""]:
        if line.startswith("|"):
            block.append(line.count("|"))
        elif block:
            assert len(set(block)) == 1, block
            block = []


def test_render(tmp_path):
    items = h1_items(20) + batch(8, 5, 5, NORMAL) + [(sample(1, NORMAL), si.ImageScore(si.NO_FACE, 0))]
    text = rp.render(rows_of(tmp_path, items), "skor.csv", dt.date(2026, 12, 3))
    assert text.startswith("# Deney 1 (D6): CelebA-Spoof")
    assert "2026-12-03" in text and "elle düzenlemeyin" in text
    assert rp.H1_TEXT in text
    assert "| ISO tarzı (birincil) | %4,00 | sağlandı |" in text
    assert "**doğrulandı**" in text
    assert "Canlı görüntülerde ışık etiketi yok" in text
    assert "Tablet (Pad), kart dışı" in text and "| 8 | Pad | kart dışı |" in text
    assert "Fisher" not in text.split("## 4.")[0]  # H1 tablosunda büyük örneklem: ki-kare
    assert "## 5. Skor dağılımı" in text
    assert_tables_consistent(text)


def test_oversized_frames_counted_as_capture_failures(tmp_path):
    """Kare sınırını aşan (VALIDATION_ERROR) görüntü: ISO'da paydaya girmez, sistem düzeyinde ret; tabloda görünür."""
    too_big = si.ImageScore(si.VALIDATION_ERROR, 0)
    items = h1_items(20) + [(sample(9, NORMAL), too_big), (sample(0), too_big), (sample(0), too_big)]
    rows = rows_of(tmp_path, items)
    lives = [r for r in rows if r.live]
    assert rp.error_rate(lives, rp.ISO) == Rate(4, 100)
    assert rp.error_rate(lives, rp.SYSTEM) == Rate(6, 102)
    text = rp.render(rows, "skor.csv", dt.date(2026, 12, 3))
    capture = text.split("## 3.")[1].split("## 4.")[0]
    header = next(line for line in capture.splitlines() if line.startswith("| Sınıf"))
    assert "VALIDATION_ERROR" in header
    live_row = next(line for line in capture.splitlines() if line.startswith("| Canlı |"))
    cells = [c.strip() for c in live_row.strip("|").split("|")]
    assert cells[header.strip("|").split("|").index(" VALIDATION_ERROR ")] == "2"
    assert_tables_consistent(text)


def test_render_skips_empty_light_levels(tmp_path):
    """Saldırısı olmayan ışık düzeyi tabloya girmez; ikincil test yalnızca veri olan düzeylerle yapılır."""
    items = h1_items(20) + batch(1, 20, 1, 2)  # Normal, Dark ve Strong var; Back yok
    text = rp.render(rows_of(tmp_path, items), "skor.csv", dt.date(2026, 12, 3))
    light_section = text.split("## 4.")[1].split("## 5.")[0]
    assert "| Strong |" in light_section and "| Back |" not in light_section
    assert "İkincil: 3 düzey (Normal, Strong, Dark)" in light_section
    assert_tables_consistent(text)


def test_main_end_to_end(tmp_path, capsys):
    path = write(tmp_path, h1_items(20))
    out = tmp_path / "sonuc.md"
    assert rp.main([str(path), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "H1 (ISO tarzı): doğrulandı" in printed
    assert out.read_text(encoding="utf-8").startswith("# Deney 1")


def test_main_bad_csv(tmp_path):
    bad = tmp_path / "x.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    assert rp.main([str(bad), "--out", str(tmp_path / "o.md")]) == 2
    assert rp.main([str(tmp_path / "yok.csv"), "--out", str(tmp_path / "o.md")]) == 2


# ---------- kapsam (score_images --only-present) ----------

def write_with_coverage(tmp_path, items, coverage, name="skor.csv"):
    plain = write(tmp_path, items, name="_duz.csv")
    path = tmp_path / name
    path.write_text(coverage.csv_line() + plain.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def test_read_scores_with_and_without_coverage(tmp_path):
    items = h1_items(20)
    rows, coverage = rp.read_scores(write(tmp_path, items))
    assert coverage is None and len(rows) == len(items)
    path = write_with_coverage(tmp_path, items, si.Coverage(len(items), 67170))
    rows2, coverage2 = rp.read_scores(path)
    assert coverage2 == si.Coverage(len(items), 67170) and rows2 == rows
    assert rp.read_rows(path) == rows


def test_read_scores_rejects_row_count_mismatch(tmp_path):
    items = h1_items(20)
    path = write_with_coverage(tmp_path, items, si.Coverage(len(items) + 5, 67170))
    with pytest.raises(ValueError, match="yarıda"):
        rp.read_scores(path)


def test_render_coverage_section(tmp_path):
    items = h1_items(20)
    n = len(items)
    rows, coverage = rp.read_scores(write_with_coverage(tmp_path, items, si.Coverage(n, 67170)))
    text = rp.render(rows, "skor.csv", dt.date(2026, 12, 18), coverage)
    section = text.split("## Kapsam")[1].split("## H1")[0]
    assert f"**Test kümesinin alt kümesi: {n}/67.170 görüntü (%" in section
    assert f"diğer {si.fmt_int(67170 - n)} görüntü skorlanmadı" in section
    assert "rastgele seçilmedi" in section
    assert text.index("## Kapsam") < text.index("## H1")
    assert "## Kapsam" not in rp.render(rows, "skor.csv", dt.date(2026, 12, 18))
    assert_tables_consistent(text)


def test_main_writes_coverage(tmp_path, capsys):
    items = h1_items(20)
    path = write_with_coverage(tmp_path, items, si.Coverage(len(items), 67170))
    out = tmp_path / "sonuc.md"
    assert rp.main([str(path), "--out", str(out)]) == 0
    assert "Kapsam: test kümesinin alt kümesi" in capsys.readouterr().out
    assert "## Kapsam" in out.read_text(encoding="utf-8")