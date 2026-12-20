"""D6: APCER/BPCER/ACER, Wilson aralığı, ki-kare/Fisher ve H1 kararı; elle hesaplanmış değerlerle."""

import math

import pytest

from deney1.metrics import (
    H1Verdict,
    IndependenceTest,
    Rate,
    acer,
    independence_test,
    wilson,
)

Z = 1.959963984540054  # %95 için normal dağılımın 0,975 yüzdeliği


def wilson_by_hand(k: int, n: int) -> tuple[float, float]:
    p = k / n
    center = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return center - half, center + half


# ---------- Wilson ----------

@pytest.mark.parametrize("k,n", [(0, 30), (5, 50), (10, 100), (1, 1), (30, 30), (7, 240)])
def test_wilson_matches_formula(k, n):
    low, high = wilson(k, n)
    exp_low, exp_high = wilson_by_hand(k, n)
    assert low == pytest.approx(max(exp_low, 0.0), abs=1e-12)
    assert high == pytest.approx(min(exp_high, 1.0), abs=1e-12)


def test_wilson_known_values():
    # Plandaki tablo: 0/30 → üst sınır %11,4; 5/50 → %4,3 – %21,4
    assert wilson(0, 30)[1] == pytest.approx(0.1135, abs=1e-4)
    low, high = wilson(5, 50)
    assert (round(low, 4), round(high, 4)) == (0.0435, 0.2136)


def test_wilson_undefined_and_invalid():
    assert wilson(0, 0) is None
    for k, n in [(-1, 5), (6, 5), (0, -1)]:
        with pytest.raises(ValueError):
            wilson(k, n)


# ---------- Rate ve ACER ----------

def test_rate():
    r = Rate(3, 12)
    assert r.value == 0.25
    assert r.ci == wilson(3, 12)
    assert Rate(0, 0).value is None and Rate(0, 0).ci is None
    assert Rate(1, 4) + Rate(2, 6) == Rate(3, 10)
    with pytest.raises(ValueError):
        Rate(5, 4)


def test_acer_uses_max_apcer():
    groups = {"basili": Rate(1, 10), "telefon": Rate(3, 10), "dizustu": Rate(0, 10)}
    assert acer(groups, Rate(1, 20)) == pytest.approx((0.3 + 0.05) / 2)


def test_acer_undefined_when_a_group_or_bpcer_is_empty():
    assert acer({"a": Rate(1, 10), "b": Rate(0, 0)}, Rate(1, 10)) is None
    assert acer({"a": Rate(1, 10)}, Rate(0, 0)) is None
    assert acer({}, Rate(1, 10)) is None


# ---------- bağımsızlık testi ----------

def test_chi2_2x2_with_yates():
    # a=10, b=90, c=30, d=70; Yates: N(|ad−bc| − N/2)² / ((a+b)(c+d)(a+c)(b+d)) = 11,28125
    t = independence_test([Rate(10, 100), Rate(30, 100)])
    assert t.table == ((10, 90), (30, 70))
    assert t.yates and t.dof == 1 and t.fisher_p is None
    assert t.chi2 == pytest.approx(11.28125)
    assert t.min_expected == pytest.approx(20.0)
    assert t.method == "ki-kare (Yates düzeltmeli)"
    assert t.p_value == t.chi2_p and t.significant


def test_fisher_when_expected_below_five():
    # [[0, 10], [3, 7]]: en küçük beklenen 1,5; iki yönlü Fisher p = 2 × C(10,3)/C(20,3) = 240/1140
    t = independence_test([Rate(0, 10), Rate(3, 10)])
    assert t.min_expected == pytest.approx(1.5)
    assert t.fisher_p == pytest.approx(240 / 1140)
    assert t.p_value == t.fisher_p
    assert t.method.startswith("Fisher")
    assert not t.significant


def test_four_levels_no_yates_no_fisher():
    t = independence_test([Rate(2, 50), Rate(3, 50), Rate(4, 50), Rate(20, 50)])
    assert t.dof == 3 and not t.yates and t.fisher_p is None
    assert t.method == "ki-kare"
    assert t.significant
    # 29 hata / 200 sunum → her satırda beklenen hata 7,25, beklenen doğru 42,75
    assert t.min_expected == pytest.approx(7.25) and not t.low_expected


def test_low_expected_beyond_2x2_is_flagged_without_fisher():
    t = independence_test([Rate(0, 10), Rate(1, 10), Rate(2, 10)])
    assert t.min_expected == pytest.approx(1.0)
    assert t.low_expected and t.fisher_p is None and t.method == "ki-kare"


def test_undefined_tables():
    assert independence_test([Rate(1, 10)]) is None              # tek koşul
    assert independence_test([Rate(1, 10), Rate(0, 0)]) is None  # boş koşul
    assert independence_test([Rate(0, 10), Rate(0, 20)]) is None  # hiç hata yok
    assert independence_test([Rate(10, 10), Rate(5, 5)]) is None  # hepsi hata


# ---------- H1 ----------

def sig_test() -> IndependenceTest:
    return independence_test([Rate(6, 150), Rate(60, 150)])


def test_h1_confirmed():
    v = H1Verdict(acer_normal=0.04, error_normal=0.04, error_low=0.40, test=sig_test())
    assert v.part1 and v.part2 and v.verdict == "doğrulandı"


def test_h1_part1_fails_at_limit():
    v = H1Verdict(acer_normal=0.10, error_normal=0.04, error_low=0.40, test=sig_test())
    assert v.part1 is False and v.verdict == "doğrulanmadı"


def test_h1_part2_needs_increase_not_only_significance():
    t = independence_test([Rate(60, 150), Rate(6, 150)])
    v = H1Verdict(acer_normal=0.04, error_normal=0.40, error_low=0.04, test=t)
    assert t.significant and v.part2 is False and v.verdict == "doğrulanmadı"


def test_h1_part2_not_significant():
    t = independence_test([Rate(6, 150), Rate(8, 150)])
    v = H1Verdict(acer_normal=0.04, error_normal=0.04, error_low=8 / 150, test=t)
    assert not t.significant and v.part2 is False and v.verdict == "doğrulanmadı"


def test_h1_no_errors_anywhere_means_no_increase():
    v = H1Verdict(acer_normal=0.0, error_normal=0.0, error_low=0.0, test=None)
    assert v.part2 is False and v.verdict == "doğrulanmadı"


def test_h1_cannot_be_evaluated_without_data():
    assert H1Verdict(None, 0.1, 0.2, sig_test()).verdict == "değerlendirilemedi"
    assert H1Verdict(0.05, 0.1, None, None).verdict == "değerlendirilemedi"
