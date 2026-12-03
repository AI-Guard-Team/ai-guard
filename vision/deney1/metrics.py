"""Deney 1 metrikleri: APCER, BPCER, ACER, %95 Wilson aralığı ve ışık koşulu için bağımsızlık testi.

Tanımlar (docs/deney1/README.md):
- APCER (saldırı türü başına) = canlı kabul edilen saldırı sunumu / o türdeki saldırı sunumu.
- BPCER = saldırı sayılan canlı sunum / canlı sunum.
- ACER = (en büyük APCER + BPCER) / 2; en büyük APCER kartın üç saldırı grubu üzerinden alınır.
- Wilson aralığı: statsmodels proportion_confint(method="wilson"), α = 0,05.
- Işık: scipy.stats.chi2_contingency (2×2'de Yates düzeltmesi açık); 2×2 tabloda beklenen değerlerden biri 5'in
  altındaysa karar Fisher'ın kesin testiyle (scipy.stats.fisher_exact) verilir, ki-kare yine raporlanır.

Bu modül model ve veri setinden bağımsızdır; sayımlarla çalışır.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.stats import chi2_contingency, fisher_exact
from statsmodels.stats.proportion import proportion_confint

ALPHA = 0.05
MIN_EXPECTED = 5  # ki-kare yaklaşımının olağan koşulu: her hücrede beklenen değer en az 5


def wilson(errors: int, total: int, alpha: float = ALPHA) -> tuple[float, float] | None:
    """%(1 − α) Wilson aralığı; total = 0 ise tanımsız (None)."""
    _check_counts(errors, total)
    if total == 0:
        return None
    low, high = proportion_confint(errors, total, alpha=alpha, method="wilson")
    return float(low), float(high)


def _check_counts(errors: int, total: int) -> None:
    if errors < 0 or total < 0 or errors > total:
        raise ValueError(f"Geçersiz sayım: {errors}/{total}")


@dataclass(frozen=True)
class Rate:
    """Bir hata oranı: errors / total. total = 0 ise oran ve aralık tanımsız (None)."""

    errors: int
    total: int

    def __post_init__(self) -> None:
        _check_counts(self.errors, self.total)

    @property
    def value(self) -> float | None:
        return self.errors / self.total if self.total else None

    @property
    def ci(self) -> tuple[float, float] | None:
        return wilson(self.errors, self.total)

    def __add__(self, other: Rate) -> Rate:
        return Rate(self.errors + other.errors, self.total + other.total)


def acer(apcer_by_group: Mapping[str, Rate], bpcer: Rate) -> float | None:
    """(max APCER + BPCER) / 2. Gruplardan biri boşsa ya da BPCER tanımsızsa ACER de tanımsız (None):
    eksik bir grupla hesaplanan en büyük APCER olduğundan küçük görünürdü."""
    values = [rate.value for rate in apcer_by_group.values()]
    if not values or any(v is None for v in values) or bpcer.value is None:
        return None
    return (max(values) + bpcer.value) / 2


@dataclass(frozen=True)
class IndependenceTest:
    """Koşul × (hata, doğru) tablosunda bağımsızlık testi. Satırlar koşullar (ör. normal, düşük ışık)."""

    table: tuple[tuple[int, int], ...]
    chi2: float
    dof: int
    chi2_p: float
    yates: bool  # 2×2'de düzeltme uygulandı mı
    min_expected: float
    fisher_p: float | None  # yalnızca 2×2 ve beklenen < 5 ise
    alpha: float = ALPHA

    @property
    def method(self) -> str:
        if self.fisher_p is not None:
            return "Fisher kesin testi (beklenen < 5)"
        return "ki-kare (Yates düzeltmeli)" if self.yates else "ki-kare"

    @property
    def p_value(self) -> float:
        """Kararı veren p değeri: Fisher uygulandıysa onunki, değilse ki-karenin."""
        return self.fisher_p if self.fisher_p is not None else self.chi2_p

    @property
    def significant(self) -> bool:
        return self.p_value < self.alpha

    @property
    def low_expected(self) -> bool:
        """Beklenen değerlerden biri 5'in altında; 2×2 dışında Fisher yok, ki-kare sonucu temkinli okunmalı."""
        return self.min_expected < MIN_EXPECTED


def independence_test(rows: Sequence[Rate], alpha: float = ALPHA) -> IndependenceTest | None:
    """Her Rate bir koşulun (hata, doğru) satırı. Boş satır atılmaz, tablo tanımsız sayılır.

    Test tanımsızsa None: iki satırdan az, boş bir satır ya da tüm sunumlar aynı sonuçta (hiç hata yok veya hepsi
    hata). Son durumda koşullar arasında fark yok demektir; rapor bunu ayrıca yazar.
    """
    if len(rows) < 2 or any(r.total == 0 for r in rows):
        return None
    table = np.array([[r.errors, r.total - r.errors] for r in rows], dtype=np.int64)
    if (table.sum(axis=0) == 0).any():
        return None
    two_by_two = table.shape == (2, 2)
    chi2, p, dof, expected = chi2_contingency(table, correction=True)
    min_expected = float(expected.min())
    fisher_p = None
    if two_by_two and min_expected < MIN_EXPECTED:
        fisher_p = float(fisher_exact(table).pvalue)
    return IndependenceTest(
        table=tuple((int(a), int(b)) for a, b in table),
        chi2=float(chi2), dof=int(dof), chi2_p=float(p), yates=two_by_two,
        min_expected=min_expected, fisher_p=fisher_p, alpha=alpha,
    )


H1_ACER_LIMIT = 0.10  # Öneri Formu 1.1: normal ışıkta ACER %10'un altında


@dataclass(frozen=True)
class H1Verdict:
    """H1: "Normal iç mekân aydınlatmasında ACER %10'un altındadır; düşük ışıkta hata oranı anlamlı biçimde artar."

    1. kısım: ACER(normal) < 0,10. 2. kısım: normal–düşük ışık testi anlamlı **ve** hata oranı düşük ışıkta daha
    yüksek (iki yönlü test anlamlı olsa bile hata düşük ışıkta azalmışsa hipotez desteklenmez).
    """

    acer_normal: float | None
    error_normal: float | None
    error_low: float | None
    test: IndependenceTest | None

    @property
    def part1(self) -> bool | None:
        return None if self.acer_normal is None else self.acer_normal < H1_ACER_LIMIT

    @property
    def part2(self) -> bool | None:
        if self.error_normal is None or self.error_low is None:
            return None
        if self.test is None:  # iki koşulda da hata yok ya da hepsi hata: artış yok
            return False
        return self.test.significant and self.error_low > self.error_normal

    @property
    def verdict(self) -> str:
        if self.part1 is None or self.part2 is None:
            return "değerlendirilemedi"
        return "doğrulandı" if self.part1 and self.part2 else "doğrulanmadı"
