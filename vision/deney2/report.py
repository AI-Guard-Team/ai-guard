"""Deney 2 analizi (D7): sonuç tabloları (Markdown).

İki rapor:
- **Toplu rapor** (`summary_markdown`): yalnızca toplu sayılar; oturum kimliği (P kodu) içermez. Repoya girebilen tek
  çıktı (docs/deney2/sonuclar.md).
- **Oturum raporu** (`session_markdown`, `session_csv_rows`): oturum başına kaçırma, yanlış alarm ve bölünme; P kodu
  içerdiği için yalnızca kayıtların yanında, şifreli diskte.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from deney2.evaluate import (
    H2_GAZE_MIN_SEC,
    ROW_TYPES,
    Counts,
    SessionEval,
    Summary,
)
from deney2.scenario import SYSTEM_EVENT_TYPES, WHISPER


@dataclass
class RunInfo:
    """Raporun kapsamı: kaç oturum hangi nedenle dışarıda kaldı (toplu raporda yalnızca sayılar)."""

    excluded: list[str] = field(default_factory=list)
    exclude_reason: str | None = None
    unlabeled: list[str] = field(default_factory=list)
    awaiting_consensus: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    label_sources: dict[str, int] = field(default_factory=dict)   # dosya adı eki → oturum sayısı
    other_events: dict[str, int] = field(default_factory=dict)     # sistemin etiketle karşılaştırılmayan olayları


def _num(value: float | None, digits: int = 2) -> str:
    return "–" if value is None else f"{value:.{digits}f}".replace(".", ",")


def _ci(ci: tuple[float, float] | None, digits: int = 2) -> str:
    return "–" if ci is None else f"[{_num(ci[0], digits)}; {_num(ci[1], digits)}]"


def _table(header: list[str], rows: list[list[str]], align: str | None = None) -> list[str]:
    align = align or "l" + "r" * (len(header) - 1)
    sep = ["---:" if a == "r" else "---" for a in align]
    return ["| " + " | ".join(header) + " |", "| " + " | ".join(sep) + " |",
            *("| " + " | ".join(r) + " |" for r in rows)]


def _counts_row(name: str, c: Counts, with_fp: bool = True) -> list[str]:
    return [name, str(c.labels), str(c.tp), str(c.fn),
            str(c.fp) if with_fp else "–", str(c.splits) if with_fp else "–",
            _num(c.recall), _ci(c.recall_ci),
            _num(c.precision) if with_fp else "–", _ci(c.precision_ci) if with_fp else "–",
            _num(c.f1) if with_fp else "–"]


COUNT_HEADER = ["Tür", "Etiket", "TP", "FN", "FP", "Bölünme", "Recall", "%95 GA", "Precision", "%95 GA", "F1"]


def summary_markdown(main: Summary, sensitivity: Summary, info: RunInfo, title: str = "Deney 2 sonuçları (D7, H2)") -> list[str]:
    """Toplu rapor; oturum kimliği yok."""
    lines = [f"# {title}", ""]
    lines += [
        ("Kurallar ve tanımlar: [README](README.md) \"D7'ye notlar\", MIMARI-KARARLAR K-61. Recall, precision ve F1 "
        "senaryolu oturumlardan; saatlik yanlış alarm temiz oturumlardan. Eşleştirme ±2 sn, bire bir. GA: %95 güven "
        "aralığı (oranlarda Wilson, saatlik yanlış alarmda Poisson kesin). H2 kararı nokta tahminine göre."),
        "",
        "## Kapsam",
        "",
        (f"- Senaryolu oturum: {main.scenario_sessions}; temiz oturum: {main.clean_sessions} "
        f"({_num(main.clean_hours)} saat)."),
    ]
    if info.label_sources:
        lines.append("- Etiket kaynağı: " + ", ".join(f"`{k}` {v} oturum" for k, v in sorted(info.label_sources.items())) + ".")
    if info.excluded:
        reason = f" Gerekçe: {info.exclude_reason}" if info.exclude_reason else ""
        lines.append(f"- Hariç tutulan (duyarlılık analizi): {len(info.excluded)} oturum.{reason}")
    if info.unlabeled:
        lines.append(f"- Etiketsiz olduğu için analize girmeyen: {len(info.unlabeled)} oturum.")
    if info.awaiting_consensus:
        lines.append(f"- Uzlaşma bekleyen (yalnızca `_etiket_1/_2.csv` var): {len(info.awaiting_consensus)} oturum.")
    if info.errors:
        lines.append(f"- Hata nedeniyle analize girmeyen: {len(info.errors)} oturum.")
    if info.other_events:
        lines.append("- Sistemin karşılaştırılmayan olayları: "
                     + ", ".join(f"{k} {v}" for k, v in sorted(info.other_events.items())) + ".")

    lines += ["", "## H2", ""]
    lines += _table(["Ölçüt", "Hedef", "Değer", "%95 GA", "n", "Karar"],
                    [[r.name, r.target, _num(r.value), _ci(r.ci), r.n, r.verdict] for r in main.h2_rows()])

    lines += ["", "## Olay türü başına (senaryolu oturumlar)", ""]
    rows = [_counts_row(t, main.scenario[t]) for t in SYSTEM_EVENT_TYPES]
    rows.append(_counts_row(f"GAZE_AWAY (≥ {H2_GAZE_MIN_SEC:g} sn)", main.gaze_h2, with_fp=False))
    rows.append(_counts_row(f"{WHISPER} (fısıltı)", main.scenario[WHISPER], with_fp=False))
    rows.append(_counts_row("SPEECH + fısıltı (bilgi)", main.speech_any))
    lines += _table(COUNT_HEADER, rows)
    lines += [
        "",
        ("Fısıltı: sistemin SPEECH olayları önce SPEECH etiketleriyle, artanlar SPEECH_WHISPER etiketleriyle "
        "eşleştirilir. Fısıltıyı yakalayan SPEECH olayı yanlış alarm değildir ama H2'nin SPEECH recall'una girmez. "
        "Bölünme: aynı etikete denk gelen ek SPEECH bölümü (yanlış alarm sayılmaz)."),
    ]

    lines += ["", "## Temiz oturumlarda yanlış alarm", ""]
    fa_rows = []
    for t in (*SYSTEM_EVENT_TYPES, None):
        rate = main.alarm_rate(t)
        fa_rows.append([t or "Toplam", str(rate.count), _num(rate.per_hour), _ci(rate.ci)])
    lines += _table(["Tür", "Yanlış alarm", "Saatte", "%95 GA"], fa_rows)
    real = {t: n for t, n in main.clean_real.items() if n}
    if real:
        lines += ["", "Temiz oturumlardaki etiketli gerçek olaylar (yanlış alarm sayılmadı): "
                  + ", ".join(f"{t} {n}" for t, n in real.items()) + "."]

    lines += ["", "## Duyarlılık: bölünme kuralı bütün türlerde", "",
              ("Ana sonuçlarda bölünme kuralı yalnızca SPEECH'te (README D7 notu 2). Aşağıda aynı kural bütün türlere "
              "uygulandığında yanlış alarm ve precision."), ""]
    sens_rows = []
    for t in SYSTEM_EVENT_TYPES:
        a, b = main.scenario[t], sensitivity.scenario[t]
        sens_rows.append([t, str(a.fp), str(b.fp), str(b.splits), _num(a.precision), _num(b.precision),
                          _num(main.alarm_rate(t).per_hour), _num(sensitivity.alarm_rate(t).per_hour)])
    sens_rows.append(["Toplam (temiz, saatte)", "", "", "", "", "", _num(main.alarm_rate().per_hour),
                      _num(sensitivity.alarm_rate().per_hour)])
    lines += _table(["Tür", "FP (ana)", "FP (hepsi)", "Bölünme (hepsi)", "Precision (ana)", "Precision (hepsi)",
                     "Yanlış alarm/sa (ana)", "Yanlış alarm/sa (hepsi)"], sens_rows)

    lines += ["", "## Tür karışması", "",
              ("Bir etiketle örtüşen (±2 sn) başka türden sistem olayları: etiket sayısı (parantez içinde o etiket "
              "kendi türünde kaçırıldıysa). Ör. baş dönükken FACE_MISSING, yüze yakın telefonda FACE_MISSING."), ""]
    others = sorted({o for row in main.cross.values() for o in row})
    if others:
        cross_rows = []
        for t in ROW_TYPES:
            row = main.cross.get(t, {})
            if row:
                cross_rows.append([t, *(f"{row[o][0]} ({row[o][1]})" if o in row else "0" for o in others)])
        lines += _table(["Etiket \\ Sistem", *others], cross_rows)
    else:
        lines.append("Başka türden örtüşen sistem olayı yok.")
    return lines


# ---------- Oturum raporu (repo dışı) ----------

SESSION_COLUMNS = ("session_id", "event_type", "labels", "tp", "fn", "fp", "splits")


def session_csv_rows(sessions: list[SessionEval]) -> list[dict]:
    rows = []
    for s in sessions:
        for t in ROW_TYPES:
            te = s.by_type[t]
            rows.append({"session_id": s.session_id, "event_type": t, "labels": len(te.labels),
                         "tp": len(te.matched), "fn": len(te.missed), "fp": len(te.false_alarms),
                         "splits": len(te.splits)})
    return rows


def _t(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"{int(m):02d}:{s:04.1f}"


def session_markdown(sessions: list[SessionEval], info: RunInfo) -> list[str]:
    """Oturum başına kaçırma ve yanlış alarm; P kodu içerir, repoya girmez."""
    lines = ["# Deney 2 oturum raporu (repo dışı; P kodu içerir)", ""]
    for name, ids in (("Hariç tutulan", info.excluded), ("Etiketsiz", info.unlabeled),
                      ("Uzlaşma bekleyen", info.awaiting_consensus)):
        if ids:
            lines.append(f"- {name}: {', '.join(sorted(ids))}")
    for e in info.errors:
        lines.append(f"- HATA: {e}")
    lines += [""]
    rows = []
    for s in sessions:
        missed = sum(len(s.by_type[t].missed) for t in ROW_TYPES)
        fa = sum(len(s.by_type[t].false_alarms) for t in SYSTEM_EVENT_TYPES)
        splits = sum(len(s.by_type[t].splits) for t in SYSTEM_EVENT_TYPES)
        labels = sum(len(s.by_type[t].labels) for t in ROW_TYPES)
        rows.append([s.session_id, str(labels), str(missed), str(fa), str(splits)])
    lines += _table(["Oturum", "Etiket", "Kaçırma", "Yanlış alarm", "Bölünme"], rows)
    lines += ["", "## Ayrıntı", ""]
    for s in sessions:
        details = []
        for t in ROW_TYPES:
            te = s.by_type[t]
            details += [f"  - {_t(lb.start_sec)}–{_t(lb.end_sec)} {t}: kaçırıldı" for lb in te.missed]
            details += [f"  - {_t(e.start_sec)}–{_t(e.end_sec)} {t}: yanlış alarm" for e in te.false_alarms]
        if details:
            lines += [f"- {s.session_id}", *details]
    return lines
