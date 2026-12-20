"""Deney 2 kayıt kontrolü (D3): çözünürlük, kare hızı, düşen kare, ses ve ses–görüntü senkronu.

    cd vision
    .venv\\Scripts\\python -m deney2.check_recording E:\\deney2\\P00_deneme.mkv
    .venv\\Scripts\\python -m deney2.check_recording E:\\deney2\\P07_senaryolu_A.mkv

Her kayıttan sonra operatör çalıştırır (protokol). Dosya yanında <oturum>_meta.json varsa planlanan süre de
karşılaştırılır. Bütün kontroller geçerse çıkış kodu 0, biri geçmezse 1. Hiçbir şey diske yazılmaz.

Senkron iki yoldan kontrol edilir (K-56):
1. Yapı: iki akışın başlangıç ve bitiş farkı; ardışık ses çerçeveleri arasındaki en büyük boşluk (düşen ses).
   Damga aralığı ile örnek süresinin farkı bilgi olarak yazılır: ses aygıt saatine göre yerleştirildiği için
   senkronu bozmaz.
2. Alkış: sesteki tek ve ayrık alkışlar bulunur (art arda alkış kümeleri kullanılmaz), her birinin ±0,5 sn
   çevresinde karedeki hareketin en büyük olduğu an aranır; fark = ses anı − görüntü anı. Deneme oturumunda en az
   bir tek alkış bulunmalı ve her alkışın farkı ≤ 0,2 sn olmalı (hareket tepesi temas anını ±3–4 kare
   belirsizlikle verir; ölçüt kaba kaymalar için, asıl güvence yapısal kontroller).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import av
import numpy as np

EXPECTED_SIZE = (640, 480)
FPS = 30
FPS_RANGE = (28.0, 31.0)
MAX_DROPPED_RATIO = 0.01
MIN_AUDIO_DBFS = -60.0
MAX_EDGE_DIFF_SEC = 0.2
MAX_DURATION_DIFF_SEC = 1.0
# Görsel tahmin (hareket tepesi) temas anını ancak ±3–4 kare bulabiliyor: deneme kaydında aynı akıştaki iki alkış +2
# ve +124 ms verdi. Ölçüt bu yüzden 0,2 sn; kaba kaymaları yakalar, D7'nin ±2 sn toleransının çok altında (K-56).
MAX_CLAP_OFFSET_SEC = 0.2
MAX_AUDIO_GAP_SEC = 0.1
CLAP_SEARCH_SEC = 0.5
CLAP_ISOLATION_SEC = 0.5   # bundan kısa arayla gelen yükselişler aynı küme
CLAP_MAX_SPAN_SEC = 0.15   # tek alkış (yankı dahil) kümesinin en fazla yayılımı
MAX_CLAPS = 6
ENV_WINDOW_SEC = 0.01


@dataclass
class Check:
    name: str
    ok: bool | None   # None: yalnızca bilgi
    detail: str


@dataclass
class Clap:
    audio_sec: float
    video_sec: float

    @property
    def offset_sec(self) -> float:
        return self.audio_sec - self.video_sec


@dataclass
class Report:
    width: int = 0
    height: int = 0
    video_frames: int = 0
    video_start: float | None = None
    video_end: float | None = None
    avg_fps: float | None = None
    dropped_frames: int = 0
    max_gap_sec: float = 0.0
    audio_rate: int = 0
    audio_channels: int = 0
    audio_samples: int = 0
    audio_start: float | None = None
    audio_end: float | None = None
    audio_drift_sec: float | None = None
    audio_max_gap_sec: float = 0.0
    audio_dbfs: float | None = None
    claps: list[Clap] = field(default_factory=list)
    clap_bursts: int = 0
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok is not False for c in self.checks)

    @property
    def clap_offset_sec(self) -> float | None:
        return float(np.median([c.offset_sec for c in self.claps])) if self.claps else None


def read_video(container: av.container.InputContainer) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    """Kare zamanları ve ardışık kareler arasındaki hareket (160x120 gri, ortalama mutlak fark)."""
    times, motion = [], []
    prev = None
    size = (0, 0)
    for frame in container.decode(video=0):
        if frame.pts is None:
            continue
        size = (frame.width, frame.height)
        gray = frame.reformat(width=160, height=120, format="gray").to_ndarray().astype(np.float32)
        times.append(float(frame.pts * frame.time_base))
        motion.append(0.0 if prev is None else float(np.mean(np.abs(gray - prev))))
        prev = gray
    return np.array(times), np.array(motion), size


@dataclass
class Audio:
    samples: np.ndarray
    rate: int = 0
    channels: int = 0
    start: float | None = None
    end: float | None = None      # son damga + son çerçevenin süresi
    max_gap_sec: float = 0.0      # ardışık çerçeveler arasındaki en büyük boşluk (düşen ses)


def read_audio(container: av.container.InputContainer) -> Audio:
    """Mono float örnekler [-1, 1] ve damga bilgileri."""
    chunks, rate, channels = [], 0, 0
    start = end = None
    max_gap = 0.0
    for frame in container.decode(audio=0):
        rate, channels = frame.sample_rate, len(frame.layout.channels)
        data = frame.to_ndarray()
        if frame.format.is_planar:
            mono = data.astype(np.float32).mean(axis=0)
        else:
            mono = data.reshape(-1, channels).astype(np.float32).mean(axis=1)
        if frame.format.name.startswith("s16"):
            mono /= 32768.0
        chunks.append(mono)
        if frame.pts is not None:
            t = float(frame.pts * frame.time_base)
            if end is not None:
                max_gap = max(max_gap, t - end)
            start = t if start is None else start
            end = t + frame.samples / rate
    samples = np.concatenate(chunks) if chunks else np.zeros(0, np.float32)
    return Audio(samples, rate, channels, start, end, max_gap)


def find_onsets(samples: np.ndarray, rate: int, start: float) -> tuple[list[float], int]:
    """Sesteki tek ve ayrık alkışlar: 10 ms RMS zarfının eşiği yukarı kestiği anlar kümelenir (aralarında
    CLAP_ISOLATION_SEC'ten kısa boşluk olanlar aynı küme). Kümenin yayılımı CLAP_MAX_SPAN_SEC'i geçmiyorsa (yankı dahil
    tek darbe) alkış sayılır; art arda alkış kümeleri ayrı sayılır ve kullanılmaz (hangi darbenin hangi kareye denk
    geldiği belirsiz). Dönen: en güçlü MAX_CLAPS alkışın zamanları ve kullanılmayan küme sayısı."""
    n = max(1, int(rate * ENV_WINDOW_SEC))
    usable = len(samples) // n * n
    if usable == 0:
        return [], 0
    env = np.sqrt(np.mean(samples[:usable].reshape(-1, n) ** 2, axis=1))
    peak, floor = float(env.max()), float(np.median(env))
    strong = max(10 * floor, 0.3 * peak, 0.02)   # alkış sayılacak güç
    low = max(10 * floor, 0.1 * peak, 0.01)      # kümeleme: zayıf darbeler de kümeye girsin
    above = env >= low
    rises = np.flatnonzero(above & ~np.concatenate(([False], above[:-1])))
    clusters: list[list[int]] = []
    for i in rises:
        if clusters and (i - clusters[-1][-1]) * ENV_WINDOW_SEC < CLAP_ISOLATION_SEC:
            clusters[-1].append(int(i))
        else:
            clusters.append([int(i)])
    singles, bursts = [], 0
    for cluster in clusters:
        if (cluster[-1] - cluster[0]) * ENV_WINDOW_SEC > CLAP_MAX_SPAN_SEC:
            bursts += 1
            continue
        segment = env[cluster[0]:cluster[-1] + 20]
        if float(segment.max()) < strong:
            continue
        # Başlangıç: kümenin içinde güçlü eşiği ilk aşan pencere
        first = cluster[0] + int(np.argmax(segment >= strong))
        singles.append((start + first * n / rate, float(segment.max())))
    strongest = sorted(singles, key=lambda o: -o[1])[:MAX_CLAPS]
    return sorted(t for t, _ in strongest), bursts


def match_claps(onsets: list[float], times: np.ndarray, motion: np.ndarray) -> list[Clap]:
    claps = []
    for t in onsets:
        window = np.flatnonzero(np.abs(times - t) <= CLAP_SEARCH_SEC)
        window = window[window > 0]  # ilk karenin hareketi tanımsız
        if len(window) == 0 or motion[window].max() <= 0:
            continue
        claps.append(Clap(t, float(times[window[np.argmax(motion[window])]])))
    return claps


def analyze(path: Path, meta: dict | None = None) -> Report:
    r = Report()
    with av.open(str(path)) as container:
        times, motion, (r.width, r.height) = read_video(container)
    with av.open(str(path)) as container:
        audio = read_audio(container) if container.streams.audio else Audio(np.zeros(0, np.float32))
    samples = audio.samples
    r.audio_rate, r.audio_channels, r.audio_start, r.audio_end = audio.rate, audio.channels, audio.start, audio.end
    r.audio_max_gap_sec = audio.max_gap_sec
    r.video_frames = len(times)
    if len(times):
        r.video_start, r.video_end = float(times[0]), float(times[-1]) + 1 / FPS
    if len(times) > 1:
        gaps = np.diff(times)
        r.avg_fps = (len(times) - 1) / float(times[-1] - times[0])
        r.max_gap_sec = float(gaps.max())
        r.dropped_frames = int(np.sum(np.maximum(np.round(gaps * FPS) - 1, 0)[gaps > 1.5 / FPS]))
    r.audio_samples = len(samples)
    if len(samples):
        rms = float(np.sqrt(np.mean(samples ** 2)))
        r.audio_dbfs = 20 * np.log10(max(rms, 1e-10))
        r.audio_drift_sec = (r.audio_end - r.audio_start) - len(samples) / r.audio_rate
        onsets, r.clap_bursts = find_onsets(samples, r.audio_rate, r.audio_start)
        r.claps = match_claps(onsets, times, motion)

    add = r.checks.append
    add(Check("Çözünürlük", (r.width, r.height) == EXPECTED_SIZE, f"{r.width}x{r.height}"))
    add(Check("Kare hızı", r.avg_fps is not None and FPS_RANGE[0] <= r.avg_fps <= FPS_RANGE[1],
              f"ortalama {r.avg_fps:.2f} fps, {r.video_frames} kare" if r.avg_fps else "kare yok"))
    add(Check("Düşen kare", r.video_frames > 0 and r.dropped_frames <= MAX_DROPPED_RATIO * r.video_frames,
              f"{r.dropped_frames} kare (en uzun aralık {r.max_gap_sec * 1000:.0f} ms)"))
    add(Check("Ses var", r.audio_dbfs is not None and r.audio_dbfs > MIN_AUDIO_DBFS,
              f"{r.audio_rate} Hz, {r.audio_channels} kanal, ortalama {r.audio_dbfs:.1f} dBFS"
              if r.audio_dbfs is not None else "ses akışı yok"))
    if r.audio_start is not None and r.video_start is not None:
        add(Check("Başlangıç farkı", abs(r.audio_start - r.video_start) <= MAX_EDGE_DIFF_SEC,
                  f"ses {r.audio_start:.3f} sn, görüntü {r.video_start:.3f} sn"))
        add(Check("Bitiş farkı", abs(r.audio_end - r.video_end) <= MAX_EDGE_DIFF_SEC,
                  f"ses {r.audio_end:.3f} sn, görüntü {r.video_end:.3f} sn"))
        add(Check("Ses sürekliliği", r.audio_max_gap_sec <= MAX_AUDIO_GAP_SEC,
                  f"en büyük ses boşluğu {r.audio_max_gap_sec * 1000:.0f} ms; toplam boşluk (damga aralığı − örnek "
                  f"süresi) {r.audio_drift_sec * 1000:+.0f} ms"))
    if meta and meta.get("plannedDurationSec") and r.video_end is not None:
        planned = float(meta["plannedDurationSec"])
        add(Check("Planlanan süre", abs(r.video_end - planned) <= MAX_DURATION_DIFF_SEC,
                  f"{r.video_end:.1f} sn (planlanan {planned:g})"))
    trial = bool(meta and meta.get("session") == "deneme")
    bursts = f"; art arda alkış kümesi (kullanılmadı): {r.clap_bursts}" if r.clap_bursts else ""
    if r.claps:
        offset = r.clap_offset_sec
        detail = f"medyan {offset * 1000:+.0f} ms (ses − görüntü); " + ", ".join(
            f"{c.audio_sec:.2f} sn: {c.offset_sec * 1000:+.0f} ms" for c in r.claps) + bursts
        add(Check("Alkış senkronu", all(abs(c.offset_sec) <= MAX_CLAP_OFFSET_SEC for c in r.claps), detail))
    else:
        add(Check("Alkış senkronu", False if trial else None, "tek alkış bulunamadı" + bursts))
    return r


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m deney2.check_recording", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="record_session'ın yazdığı .mkv dosyası")
    args = parser.parse_args(argv)
    if not args.video.exists():
        print(f"Dosya yok: {args.video}")
        return 1
    meta_path = args.video.with_name(args.video.stem + "_meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else None
    report = analyze(args.video, meta)
    print(f"{args.video.name}")
    for c in report.checks:
        mark = {True: "TAMAM", False: "SORUN", None: "bilgi"}[c.ok]
        print(f"  [{mark:5s}] {c.name}: {c.detail}")
    print("Sonuç: " + ("bütün kontroller geçti" if report.ok else "SORUN VAR, protokoldeki sorun giderme bölümüne bakın"))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
