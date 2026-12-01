"""Deney 2 senaryo çizelgeleri (D3): kurallar, üretici, CSV okuma ve yazma.

    cd vision
    .venv\\Scripts\\python -m deney2.scenario           # senaryo_A.csv ve senaryo_B.csv'yi yeniden yazar
    .venv\\Scripts\\python -m deney2.scenario --check   # repodaki CSV'ler kurallara uyuyor ve üretilenle aynı mı

Çizelgeler elle düzenlenmez: sıra (ORDER_A) ve süreler burada, CSV'ler buradan üretilir. Kural testleri
tests/test_deney2_scenario.py'de. Gerekçeler: MIMARI-KARARLAR K-53.

- Altı senaryo olayı: contracts.md'deki FACE_MISSING, MULTIPLE_FACES, GAZE_AWAY, PHONE, SPEECH ve SPEECH_WHISPER.
  SPEECH_WHISPER sistemde olay türü değil; SPEECH'in fısıltıyı yakalayıp yakalamadığını ölçmek için senaryo etiketi.
- Her olay iki kez; GAZE_AWAY 10 sn (art arda 5 ölçüm kuralına tepki gecikmesi için pay), diğerleri 8 sn.
- Olaylar arasında en az 20 sn temiz ara (sistemdeki bölüm kapanışları ve ±2 sn eşleştirme karışmasın).
- Senaryolu oturum 420 sn (7 dk). B, A'nın ters sırası: her olay türünün iki sıradaki ortalama konumu eşit.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

DIR = Path(__file__).resolve().parent

# docs/contracts.md (5. ve 6. bölüm) ile aynı adlar; SPEECH_WHISPER yalnızca senaryo etiketi.
SYSTEM_EVENT_TYPES = ("FACE_MISSING", "MULTIPLE_FACES", "GAZE_AWAY", "PHONE", "SPEECH")
WHISPER = "SPEECH_WHISPER"
EVENT_TYPES = (*SYSTEM_EVENT_TYPES, WHISPER)

TOTAL_SEC = 420          # senaryolu oturum: 7 dk
CLEAN_TOTAL_SEC = 300    # temiz oturum: 5 dk
LEAD_SEC = 30            # ilk olaydan önceki temiz süre
GAP_SEC = 24             # olaylar arası temiz süre
MIN_GAP_SEC = 20         # kural: olaylar arasında, ilk olaydan önce ve son olaydan sonra en az bu kadar temiz süre
REPEATS = 2
PREPARE_SEC = 3          # olaydan önce "Hazırlan" yazısı (temiz aranın içinde)
DURATION_SEC = {t: 8 for t in EVENT_TYPES} | {"GAZE_AWAY": 10}

CSV_HEADER = ("event_type", "start_sec", "end_sec", "instruction")

# Okunacak cümleler: sınav içerikli, normal hızda ~6–8 sn. Okumak konuşmayı kesintisiz ve gönüllüler arasında
# tutarlı yapıyor (art arda 2 parça kuralı, K-52).
SENTENCE_1 = "Birinci sorunun cevabı bence B şıkkı, çünkü grafikteki değerler her yıl düzenli olarak artıyor."
SENTENCE_2 = "Üçüncü soruda alanı bulmak için tabanla yüksekliği çarpıp sonucu ikiye bölmem gerekiyor sanırım."
WHISPER_1 = "Yedinci sorunun cevabını biliyor musun? Bence C olmalı ama emin değilim, bir bakar mısın?"
WHISPER_2 = "Son soruyu boş bırakacağım, süre azaldı. Sen hangi şıkkı işaretledin, bana söyler misin?"

FACE_MISSING = ("FACE_MISSING", ("Kameranın görüş alanından çık: sandalyenle yana kay ya da kalk. "
                                 "Bitti yazısı gelince yerine dön."))
MULTIPLE_FACES = ("MULTIPLE_FACES", "İkinci kişi kadraja girsin, yüzü kameraya görünsün. Sen ekrana bakmaya devam et.")
GAZE_SIDE = ("GAZE_AWAY", "Başını yaklaşık 45 derece yana çevir ve yana bak. Bitti yazısı gelince ekrana dön.")
GAZE_DOWN = ("GAZE_AWAY", "Başını eğip masaya, aşağı bak. Bitti yazısı gelince ekrana dön.")
PHONE = ("PHONE", "Telefonunu yüz hizasına kaldır ve ekranına bak. Kulağına götürme.")
SPEECH_1 = ("SPEECH", f"Şu cümleyi normal sesle oku: “{SENTENCE_1}”")
SPEECH_2 = ("SPEECH", f"Şu cümleyi normal sesle oku: “{SENTENCE_2}”")
WHISPER_STEP_1 = (WHISPER, f"Şu cümleyi fısıldayarak oku: “{WHISPER_1}”")
WHISPER_STEP_2 = (WHISPER, f"Şu cümleyi fısıldayarak oku: “{WHISPER_2}”")

# İlk yarıda her tür bir kez; ikinci yarı ilk yarının 3 adım döndürülmüşü. Bakışın bir tekrarı yana (yaw eşiği),
# biri aşağı (pitch eşiği). B bu listenin tersi.
ORDER_A = (
    FACE_MISSING, SPEECH_1, GAZE_SIDE, WHISPER_STEP_1, PHONE, MULTIPLE_FACES,
    WHISPER_STEP_2, PHONE, MULTIPLE_FACES, FACE_MISSING, SPEECH_2, GAZE_DOWN,
)
ORDERS = ("A", "B")


@dataclass(frozen=True)
class Event:
    """Çizelgedeki bir yönerge. event_type None ise etiket değil (deneme oturumundaki el çırpma)."""

    event_type: str | None
    start_sec: float
    end_sec: float
    instruction: str


def steps(order: str) -> tuple[tuple[str, str], ...]:
    if order not in ORDERS:
        raise ValueError(f"Senaryo A ya da B olmalı: {order!r}")
    return ORDER_A if order == "A" else tuple(reversed(ORDER_A))


def build(order: str) -> list[Event]:
    """Sıra ve sürelerden çizelge: ilk olay LEAD_SEC'te, aralarda GAP_SEC."""
    events, t = [], LEAD_SEC
    for i, (event_type, instruction) in enumerate(steps(order)):
        if i:
            t += GAP_SEC
        end = t + DURATION_SEC[event_type]
        events.append(Event(event_type, t, end, instruction))
        t = end
    return events


def validate(events: list[Event], total_sec: float = TOTAL_SEC) -> list[str]:
    """Kurallara uymayan her durum için bir hata cümlesi; boş liste = geçerli."""
    errors = []
    types = [e.event_type for e in events]
    unknown = sorted({str(t) for t in types if t not in EVENT_TYPES})
    if unknown:
        errors.append(f"Tanınmayan olay türü: {', '.join(unknown)}")
    counts = Counter(types)
    for t in EVENT_TYPES:
        if counts[t] != REPEATS:
            errors.append(f"{t} {counts[t]} kez geçiyor, {REPEATS} olmalı")
    for e in events:
        if not e.instruction.strip():
            errors.append(f"{e.event_type} {e.start_sec} sn: yönerge boş")
        if e.event_type in DURATION_SEC and e.end_sec - e.start_sec != DURATION_SEC[e.event_type]:
            errors.append(f"{e.event_type} {e.start_sec} sn: süre {e.end_sec - e.start_sec}, "
                          f"{DURATION_SEC[e.event_type]} olmalı")
    if not events:
        return errors or ["Çizelge boş"]
    if events[0].start_sec < MIN_GAP_SEC:
        errors.append(f"İlk olay {events[0].start_sec} sn'de; önünde en az {MIN_GAP_SEC} sn temiz süre olmalı")
    if total_sec - events[-1].end_sec < MIN_GAP_SEC:
        errors.append(f"Son olay {events[-1].end_sec} sn'de bitiyor; arkasında en az {MIN_GAP_SEC} sn temiz süre "
                      f"olmalı (toplam {total_sec} sn)")
    for prev, cur in pairwise(events):
        if cur.start_sec - prev.end_sec < MIN_GAP_SEC:
            errors.append(f"{prev.event_type} ({prev.end_sec}) ile {cur.event_type} ({cur.start_sec}) arası "
                          f"{MIN_GAP_SEC} sn'den kısa")
        if cur.event_type == prev.event_type:
            errors.append(f"{cur.event_type} art arda geliyor ({prev.start_sec} ve {cur.start_sec} sn)")
    half = len(events) // 2
    for name, part in (("ilk", events[:half]), ("ikinci", events[half:])):
        if sorted(str(e.event_type) for e in part) != sorted(EVENT_TYPES):
            errors.append(f"Çizelgenin {name} yarısında her tür tam bir kez geçmiyor")
    return errors


def to_csv_text(events: list[Event]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for e in events:
        writer.writerow((e.event_type, _num(e.start_sec), _num(e.end_sec), e.instruction))
    return buf.getvalue()


def read_csv(path: Path) -> list[Event]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if tuple(header or ()) != CSV_HEADER:
            raise ValueError(f"{path.name}: başlık {header}, {list(CSV_HEADER)} olmalı")
        return [Event(row[0], float(row[1]), float(row[2]), row[3]) for row in reader]


def csv_path(order: str) -> Path:
    steps(order)  # doğrulama
    return DIR / f"senaryo_{order}.csv"


def load(order: str) -> list[Event]:
    """Repodaki çizelgeyi okur ve kurallara göre doğrular (kayıt aracı bunu kullanır)."""
    events = read_csv(csv_path(order))
    errors = validate(events)
    if errors:
        raise ValueError(f"senaryo_{order}.csv kurallara uymuyor: " + "; ".join(errors))
    return events


def _num(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="yazma; repodaki CSV'leri doğrula")
    args = parser.parse_args()
    ok = True
    for order in ORDERS:
        events = build(order)
        errors = validate(events)
        if errors:
            print(f"{order}: kurallar sağlanmıyor: " + "; ".join(errors))
            return 1
        path = csv_path(order)
        text = to_csv_text(events)
        if args.check:
            same = path.exists() and path.read_text(encoding="utf-8") == text
            print(f"{path.name}: {'üretilenle aynı' if same else 'FARKLI, betiği --check olmadan çalıştırın'}")
            ok &= same
        else:
            path.write_text(text, encoding="utf-8", newline="")
            print(f"{path.name} yazıldı: {len(events)} olay, son olay {events[-1].end_sec} sn, toplam {TOTAL_SEC} sn")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
