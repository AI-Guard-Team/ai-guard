"""score_images.py'nin CSV'sinden CelebA-Spoof sonuç tabloları ve H1 kararı (D6) → Markdown.

    cd vision
    .venv\\Scripts\\python -m deney1.report C:\\datasets\\d6\\skorlar.csv --out ..\\docs\\deney1\\sonuc-celeba-spoof.md

İki değerlendirme (docs/deney1/README.md):
- ISO tarzı (birincil): APCER ve BPCER yalnızca yüzü bulunan (OK) görüntülerde; yakalanamayanlar (FTA) ayrı tabloda.
- Sistem düzeyi (ikincil): serviste NO_FACE, MULTIPLE_FACES, INVALID_IMAGE ve VALIDATION_ERROR (kare sınırı)
  "geçmedi" demek; saldırıda doğru ret, canlıda hatalı ret sayılır.
İki karar kuralı: eşik (skor ≥ config.yaml'daki eşik → canlı; birincil) ve Silent-Face test.py'nin argmax kararı
(K-29: ikisi de raporlanır).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.models.liveness import REAL_CLASS
from deney1 import celeba_spoof as cs
from deney1.metrics import (
    ALPHA,
    H1_ACER_LIMIT,
    H1Verdict,
    IndependenceTest,
    Rate,
    acer,
    independence_test,
)
from deney1.score_images import COLUMNS, OK, STATUSES, Coverage, fmt_int

ISO, SYSTEM = "iso", "sistem"
THRESHOLD_RULE, ARGMAX_RULE = "esik", "argmax"
H1_TEXT = ("H1: Normal iç mekân aydınlatmasında canlılık tespitinin ortalama sınıflandırma hata oranı (ACER) "
           "%10'un altındadır; düşük ışıkta hata oranı anlamlı biçimde artar.")


@dataclass(frozen=True)
class Row:
    path: str
    live: bool
    spoof_type: int
    illumination: int
    environment: int
    status: str
    face_count: int
    score: float | None
    probabilities: tuple[float, float, float] | None
    threshold: float

    @property
    def group(self) -> str | None:
        return cs.GROUP_OF_TYPE.get(self.spoof_type)


def _float_or_none(value: str) -> float | None:
    return float(value) if value != "" else None


def parse_row(raw: dict) -> Row:
    status = raw["status"]
    if status not in STATUSES:
        raise ValueError(f"{raw['path']}: bilinmeyen durum {status!r}")
    score = _float_or_none(raw["score"])
    probs = tuple(_float_or_none(raw[k]) for k in ("p0", "p1", "p2"))
    if status == OK and (score is None or None in probs):
        raise ValueError(f"{raw['path']}: OK satırında skor eksik")
    spoof_type = int(raw["spoof_type"])
    if spoof_type not in cs.SPOOF_TYPES:
        raise ValueError(f"{raw['path']}: bilinmeyen saldırı türü {spoof_type}")
    return Row(raw["path"], raw["live"] == "1", spoof_type, int(raw["illumination"]), int(raw["environment"]),
               status, int(raw["face_count"]), score, probs if status == OK else None, float(raw["threshold"]))


def read_scores(path: Path) -> tuple[list[Row], Coverage | None]:
    """Satırlar ve (score_images --only-present ile yazıldıysa) ilk satırdaki kapsam."""
    with open(path, newline="", encoding="utf-8") as f:
        first = f.readline()
        coverage = Coverage.parse(first) if first.startswith("#") else None
        if coverage is None:
            f.seek(0)  # eski biçim: ilk satır sütun başlığı
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{path}: sütunlar beklenenden farklı: {reader.fieldnames}")
        rows = [parse_row(raw) for raw in reader]
    if not rows:
        raise ValueError(f"{path}: satır yok")
    if coverage is not None and len(rows) != coverage.present:
        raise ValueError(f"{path}: kapsam satırı {coverage.present} görüntü diyor, CSV'de {len(rows)} satır var "
                         "(skorlama yarıda kalmış olabilir)")
    threshold_of(rows)
    return rows, coverage


def read_rows(path: Path) -> list[Row]:
    return read_scores(path)[0]


def threshold_of(rows: Sequence[Row]) -> float:
    values = {r.threshold for r in rows}
    if len(values) != 1:
        raise ValueError(f"CSV'de birden fazla eşik var: {sorted(values)}")
    return values.pop()


# ---------- hesaplar ----------

def classified_live(row: Row, rule: str) -> bool:
    """Yalnızca OK satırlar için: eşik kuralı (servis) ya da test.py'nin argmax kararı."""
    if row.status != OK:
        raise ValueError("Yüzü bulunmayan görüntü sınıflandırılmaz")
    if rule == THRESHOLD_RULE:
        return row.score >= row.threshold  # sınır değer geçer (K-29, kural 6)
    if rule == ARGMAX_RULE:
        return int(np.argmax(row.probabilities)) == REAL_CLASS
    raise ValueError(f"Bilinmeyen kural: {rule}")


def error_rate(rows: Iterable[Row], mode: str, rule: str = THRESHOLD_RULE) -> Rate:
    """Saldırı satırlarında APCER, canlı satırlarında BPCER (hata = sınıfın yanlış tahmini)."""
    if mode not in (ISO, SYSTEM):
        raise ValueError(f"Bilinmeyen değerlendirme: {mode}")
    errors = total = 0
    for r in rows:
        if r.status != OK:
            if mode == ISO:
                continue
            total += 1
            errors += r.live  # sistem düzeyi: geçmedi → canlıda hatalı ret, saldırıda doğru ret
            continue
        total += 1
        errors += classified_live(r, rule) != r.live
    return Rate(errors, total)


def failure_rate(rows: Sequence[Row]) -> Rate:
    """Yakalanamayan (yüz bulunamayan, birden fazla yüz, çözülemeyen, kare sınırını aşan) oranı."""
    return Rate(sum(r.status != OK for r in rows), len(rows))


def card_attacks(rows: Iterable[Row], light: int | None = None) -> list[Row]:
    return [r for r in rows if not r.live and r.group and (light is None or r.illumination == light)]


def live_has_light_labels(rows: Iterable[Row]) -> bool:
    return any(r.live and r.illumination != cs.NO_LABEL for r in rows)


@dataclass(frozen=True)
class Summary:
    apcer: dict[str, Rate]
    bpcer: Rate
    bpcer_all_lights: bool  # canlılarda ışık etiketi yok: BPCER tüm canlılardan

    @property
    def apcer_max(self) -> float | None:
        values = [r.value for r in self.apcer.values()]
        return None if not values or None in values else max(values)

    @property
    def acer(self) -> float | None:
        return acer(self.apcer, self.bpcer)

    @property
    def pooled_apcer(self) -> Rate:
        return sum(self.apcer.values(), Rate(0, 0))


def summarize(rows: Sequence[Row], mode: str, rule: str = THRESHOLD_RULE, light: int | None = None) -> Summary:
    attacks = card_attacks(rows, light)
    lives = [r for r in rows if r.live]
    all_lights = False
    if light is not None:
        if live_has_light_labels(rows):
            lives = [r for r in lives if r.illumination == light]
        else:
            all_lights = True
    apcer = {g: error_rate([r for r in attacks if r.group == g], mode, rule) for g in cs.CARD_GROUPS}
    return Summary(apcer, error_rate(lives, mode, rule), all_lights)


def light_rates(rows: Sequence[Row], mode: str, lights: Sequence[int], rule: str = THRESHOLD_RULE,
                select: Callable[[Row], bool] | None = None) -> list[Rate]:
    """Işık başına hata oranı; varsayılan olarak kartın üç grubundaki saldırılar birlikte (APCER)."""
    select = select or (lambda r: not r.live and r.group is not None)
    return [error_rate([r for r in rows if select(r) and r.illumination == lt], mode, rule) for lt in lights]


def h1_verdict(rows: Sequence[Row], mode: str) -> H1Verdict:
    """1. kısım ACER(normal) < 0,10; 2. kısım Normal–Dark, kartın üç grubu birlikte APCER, ki-kare/Fisher."""
    normal = summarize(rows, mode, light=cs.NORMAL_LIGHT)
    rates = light_rates(rows, mode, (cs.NORMAL_LIGHT, cs.LOW_LIGHT))
    return H1Verdict(normal.acer, rates[0].value, rates[1].value, independence_test(rates))


# ---------- biçim ----------

def num(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def pct(value: float | None) -> str:
    return "—" if value is None else f"%{num(100 * value)}"


def ci_text(rate: Rate) -> str:
    ci = rate.ci
    return "—" if ci is None else f"%{num(100 * ci[0])} – %{num(100 * ci[1])}"


def frac(rate: Rate) -> str:
    return f"{rate.errors}/{rate.total}"


def p_text(p: float) -> str:
    return "< 0,0001" if p < 0.0001 else num(p, 4)


def yes_no(value: bool | None) -> str:
    return "—" if value is None else ("sağlandı" if value else "sağlanmadı")


def table(header: Sequence[str], body: Iterable[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in body]
    return lines


def in_group(group: str) -> Callable[[Row], bool]:
    return lambda r: r.group == group


# Raporlanan sınıflar: canlı, kartın üç grubu, kart dışı türler.
CLASSES: tuple[tuple[str, Callable[[Row], bool]], ...] = (
    ("Canlı", lambda r: r.live),
    *((cs.GROUP_NAMES[g], in_group(g)) for g in cs.CARD_GROUPS),
    ("Tablet (Pad), kart dışı", lambda r: r.spoof_type == 8),
    ("Kâğıt maskeler (Face, Upper Body, Region Mask), kart dışı", lambda r: r.spoof_type in (4, 5, 6)),
    ("3D maske, kart dışı", lambda r: r.spoof_type == 10),
)


def stat_cells(test: IndependenceTest | None, rates: Sequence[Rate]) -> list[str]:
    tbl = " / ".join(frac(r) for r in rates)
    if test is None:
        return [tbl, "tanımsız (boş koşul ya da tüm sonuçlar aynı)", "—", "—", "—", "—", "—"]
    result = "anlamlı" if test.significant else "anlamlı değil"
    if test.low_expected and test.fisher_p is None:
        result += " (beklenen < 5, temkinli okunmalı)"
    return [tbl, test.method, num(test.chi2, 3), str(test.dof), p_text(test.p_value), num(test.min_expected, 1),
            result]


def coverage_section(coverage: Coverage) -> list[str]:
    return [
        "## Kapsam",
        "",
        (f"**{coverage.text().capitalize()} "
         f"({pct(coverage.present / coverage.labeled)}).** Etiket dosyasındaki diğer {fmt_int(coverage.missing)} "
         "görüntü skorlanmadı (`score_images --only-present`: diskte olmayanlar atlandı)."),
        "",
        ("Alt küme rastgele seçilmedi: diskte bulunan görüntülerden oluşuyor (ör. bölünmüş arşivin yalnızca indirilen "
         "parçaları, `celeba_zip extract --available-only`). Oranlar, aralıklar ve H1 kararı yalnızca bu alt küme "
         "için geçerli; tüm test kümesini temsil etmeyebilir."),
        "",
    ]


def render(rows: Sequence[Row], source: str, today: dt.date, coverage: Coverage | None = None) -> str:
    th = threshold_of(rows)
    light_names = cs.ILLUMINATIONS
    normal, low = cs.NORMAL_LIGHT, cs.LOW_LIGHT
    out = [
        "# Deney 1 (D6): CelebA-Spoof test alt kümesi sonuçları",
        "",
        (f"*{today.isoformat()} · `vision/deney1/report.py` ile üretildi; elle düzenlemeyin, betiği yeniden "
         f"çalıştırın. Skor dosyası: `{source}` ({len(rows)} görüntü). Eşik {num(th, 3)} (`config.yaml`, "
         "`verify.liveness_threshold`). Yöntem: [README](README.md).*"),
        "",
        *(coverage_section(coverage) if coverage is not None else []),
        "## H1",
        "",
        f"> {H1_TEXT}",
        "",
        (f"1. kısım: normal ışıkta (CelebA-Spoof `Normal`) ACER < %{num(100 * H1_ACER_LIMIT, 0)}. "
         f"2. kısım: kartın üç saldırı grubu birlikte, `Normal` ile `Dark` arasında APCER farkı "
         f"(α = {num(ALPHA)}) ve düşük ışıkta daha yüksek."),
        "",
    ]
    h1_rows = []
    for mode, name in ((ISO, "ISO tarzı (birincil)"), (SYSTEM, "Sistem düzeyi (ikincil)")):
        v = h1_verdict(rows, mode)
        test = "—" if v.test is None else f"{v.test.method}, p = {p_text(v.test.p_value)}"
        h1_rows.append([name, pct(v.acer_normal), yes_no(v.part1), f"{pct(v.error_normal)} → {pct(v.error_low)}",
                        test, yes_no(v.part2), f"**{v.verdict}**"])
    out += table(["Değerlendirme", "ACER (Normal)", "1. kısım", "APCER Normal → Dark", "Test", "2. kısım", "H1"],
                 h1_rows)
    if not live_has_light_labels(rows):
        out += ["", ("Canlı görüntülerde ışık etiketi yok; normal ışıktaki ACER'in BPCER'i tüm canlı görüntülerden "
                     "hesaplandı.")]

    # 1. Gruplar ve ACER
    out += ["", "## 1. Kartın saldırı grupları ve ACER (tüm ışık koşulları)", ""]
    iso, system = summarize(rows, ISO), summarize(rows, SYSTEM)
    body = []
    for g in cs.CARD_GROUPS:
        a, b = iso.apcer[g], system.apcer[g]
        body.append([cs.GROUP_NAMES[g] + " (APCER)", frac(a), pct(a.value), ci_text(a), frac(b), pct(b.value),
                     ci_text(b)])
    body.append(["Canlı (BPCER)", frac(iso.bpcer), pct(iso.bpcer.value), ci_text(iso.bpcer), frac(system.bpcer),
                 pct(system.bpcer.value), ci_text(system.bpcer)])
    body.append(["**En büyük APCER**", "", pct(iso.apcer_max), "", "", pct(system.apcer_max), ""])
    body.append(["**ACER**", "", pct(iso.acer), "", "", pct(system.acer), ""])
    out += table(["", "ISO: hata/N", "Oran", "%95 Wilson", "Sistem: hata/N", "Oran", "%95 Wilson"], body)

    # 2. Ham türler
    out += ["", "## 2. Ham saldırı türleri (ISO tarzı)", "",
            ("Canlı satırında oran BPCER, diğerlerinde APCER. FTA: yüzü bulunamayan, birden fazla yüzlü, "
             "çözülemeyen ya da servisin 1 MiB'lık kare sınırını aşan (VALIDATION_ERROR) görüntülerin oranı "
             "(oranın paydasına girmez)."), ""]
    body = []
    for t, name in cs.SPOOF_TYPES.items():
        sel = [r for r in rows if r.spoof_type == t]
        if not sel:
            continue
        group = "—" if t == cs.LIVE_TYPE else cs.SHORT_GROUP_NAMES.get(cs.GROUP_OF_TYPE.get(t), "kart dışı")
        e, a = error_rate(sel, ISO), error_rate(sel, ISO, ARGMAX_RULE)
        body.append([str(t), name, group, str(len(sel)), str(e.total), pct(failure_rate(sel).value), frac(e),
                     pct(e.value), ci_text(e), pct(a.value)])
    out += table(["Kod", "Tür", "Kartın grubu", "N", "Yüz bulunan", "FTA", "Hata/N", "Oran (eşik)", "%95 Wilson",
                  "Oran (test.py argmax)"], body)

    # 3. Yakalanamayanlar
    out += ["", "## 3. Yakalanamayan görüntüler", ""]
    body = []
    for name, sel_fn in CLASSES:
        sel = [r for r in rows if sel_fn(r)]
        if not sel:
            continue
        f = failure_rate(sel)
        body.append([name, str(len(sel)), *(str(sum(r.status == s for r in sel)) for s in STATUSES),
                     pct(f.value), ci_text(f)])
    out += table(["Sınıf", "N", *STATUSES, "FTA", "%95 Wilson"], body)

    # 4. Işık
    out += ["", "## 4. Işık koşulları", "",
            ("Kartın üç saldırı grubu, ISO tarzı. Işık kodları 1–4: Normal, Strong, Back, Dark; dağılım "
             "makaledeki oranlarla tutarlı (README)."), ""]
    body = []
    for lt, lname in light_names.items():
        if lt == cs.NO_LABEL:
            continue
        s = summarize(rows, ISO, light=lt)
        pooled = s.pooled_apcer
        if pooled.total == 0 and (s.bpcer_all_lights or s.bpcer.total == 0):
            continue  # bu ışıkta saldırı yok; canlılar ışığa ayrılamıyorsa satırın bilgisi yok
        body.append([lname, *(pct(s.apcer[g].value) for g in cs.CARD_GROUPS), frac(pooled), pct(pooled.value),
                     ci_text(pooled), pct(s.acer)])
    out += table(["Işık", "Basılı", "Telefon", "Dizüstü", "Toplu hata/N", "Toplu APCER", "%95 Wilson", "ACER"],
                 body)

    out += ["", "Testler (satırlar: hata/N, koşul sırasıyla):", ""]
    tests = []
    pair = (normal, low)
    pair_name = f"{light_names[normal]}–{light_names[low]}"
    for mode, name in ((ISO, "Birincil"), (SYSTEM, "Birincil, sistem düzeyi")):
        rates = light_rates(rows, mode, pair)
        tests.append([f"{name}: {pair_name}, üç grup birlikte", *stat_cells(independence_test(rates), rates)])
    # İkincil: saldırısı olan bütün ışık düzeyleri (boş düzey testi tanımsız yapmasın).
    levels = [lt for lt in light_names if lt != cs.NO_LABEL and light_rates(rows, ISO, [lt])[0].total]
    rates = light_rates(rows, ISO, levels)
    tests.append([f"İkincil: {len(levels)} düzey ({', '.join(light_names[lt] for lt in levels) or '—'})",
                  *stat_cells(independence_test(rates), rates)])
    for g in cs.CARD_GROUPS:
        rates = light_rates(rows, ISO, pair, select=in_group(g))
        tests.append([f"Bilgi: {pair_name}, {cs.SHORT_GROUP_NAMES[g].lower()}",
                      *stat_cells(independence_test(rates), rates)])
    if live_has_light_labels(rows):
        rates = light_rates(rows, ISO, pair, select=lambda r: r.live)
        tests.append([f"Canlı (BPCER): {pair_name}", *stat_cells(independence_test(rates), rates)])
    out += table(["Test", "Tablo", "Yöntem", "χ²", "sd", "p", "En küçük beklenen", "Sonuç"], tests)

    # 5. Skor dağılımı
    out += ["", "## 5. Skor dağılımı (yüzü bulunan görüntüler)", "",
            (f"Ara bölge: 1/3 ≤ skor < {num(th, 3)}. Bu bölgede test.py'nin argmax kararı iki sahte sınıfın "
             "dağılımına bağlı; servis bu bölgeyi sahte sayıyor (K-29)."), ""]
    body = []
    for name, sel_fn in CLASSES:
        sel = [r for r in rows if sel_fn(r) and r.status == OK]
        if not sel:
            continue
        scores = np.array([r.score for r in sel])
        q1, med, q3 = np.percentile(scores, [25, 50, 75])
        middle = int(np.sum((scores >= 1 / 3) & (scores < th)))
        differ = sum(classified_live(r, THRESHOLD_RULE) != classified_live(r, ARGMAX_RULE) for r in sel)
        body.append([name, str(len(sel)), num(q1, 3), num(med, 3), num(q3, 3), str(middle), str(differ)])
    out += table(["Sınıf", "n", "p25", "Medyan", "p75", "Ara bölge", "Eşik ile argmax farklı"], body)

    out += ["", "## Notlar", "",
            ("- %95 Wilson aralığı sunumların bağımsız olduğunu varsayar; CelebA-Spoof'ta aynı kişinin birden "
             "fazla görüntüsü var, aralıklar belirsizliği olduğundan dar gösterebilir."),
            "- ACER bir oran olmadığı için aralığı verilmedi.",
            "- Kaynak veri seti sonuçları ekip kayıtlarının sonuçlarından ayrı raporlanır.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m deney1.report", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scores", type=Path, help="score_images.py'nin CSV'si")
    parser.add_argument("--out", type=Path, required=True, help="Markdown çıktısı")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        rows, coverage = read_scores(args.scores)
    except (OSError, ValueError, KeyError) as e:
        print(f"CSV okunamadı: {e}", file=sys.stderr)
        return 2
    args.out.write_text(render(rows, args.scores.name, dt.date.today(), coverage), encoding="utf-8")
    if coverage is not None:
        print(f"Kapsam: {coverage.text()}")
    for mode, name in ((ISO, "ISO tarzı"), (SYSTEM, "Sistem düzeyi")):
        print(f"H1 ({name}): {h1_verdict(rows, mode).verdict}")
    print(f"Rapor: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
