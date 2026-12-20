"""Deney 3 (A6, H3) analizi: olay işleme gecikmesi, işlenemeyen kare oranı, işlemci ve bellek, Kruskal–Wallis.

    set DENEY3_DB=Host=...;  (ya da postgresql://kullanici@sunucu/aiguard; yalnızca okuma yapılıyor)
    python analiz.py --sonuclar sonuclar --kaynak sonuclar/kaynak.csv --saat-farki-ms 120 --saat-farki-kosu

**Gecikme** (kart): olay koşulunu tamamlayan karenin gönderim anı → olay kaydının veritabanına yazıldığı an
(`events.received_at`). Kamera ve ses olayları bölüm bitince, koşulu bitiren kare ya da ses parçası işlenirken aynı
istekte yazılıyor (K-45, K-52). Bu yüzden yalnızca `closedBy` "condition" (ve boşluklarda "recovered") olan olaylar
ölçülüyor; temizlik turunun (stale) ve teslimin (sessionEnd) yazdıkları kareye bağlı değil.

Olayın kayıt anı, aynı oturumun gönderim–yanıt aralığı o anı içeren isteğiyle eşleştiriliyor. Kayıt anı sunucu,
gönderim anı Locust makinesi saatiyle; `--saat-farki-ms` (sunucu − Locust) bu farkı düzeltiyor. İki bilgisayar
NTP'ye bağlı olmalı ve fark koşudan önce ölçülmeli (README). Saatten bağımsız bir kontrol olarak eşleşen isteğin
yanıt süresi de yazılıyor: olay yanıttan önce yazıldığı için gecikmenin üst sınırı.

Windows saati senkronlar arasında kayıyor; Deney 3 gecesinde fark birkaç saatte 145 → 50 → 100 ms oynadı. Düşük yükte
gecikme (~50 ms) bu oynamayla aynı boyutta olduğundan tek bir düzeltme, en hızlı olayları eşleşmenin dışına itip
ortalamayı yanlı yapıyor. `--saat-farki-kosu` farkı her koşu için verisinden kestiriyor (`saat_farkini_kestir`);
ölçülen fark arama merkezi ve sağlama olarak kalıyor (K-55).

**İşlenemeyen kare oranı** = (tik − 202 alan kare + vision'ın analiz edemediği kare) / tik. Tik: aday hiç
beklemeseydi gönderilecek kare; tarayıcı gibi önceki kare yanıtlanmadan yenisi gönderilmiyor (atlanan kare).
Vision'ın analiz edemediği kareler kamera kaynaklı MONITORING_GAP olaylarının `failedFrames` toplamı.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import os
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import stats

KAMERA_OLAYLARI = {"FACE_MISSING", "MULTIPLE_FACES", "GAZE_AWAY", "PHONE", "IDENTITY_MISMATCH"}
SES_OLAYLARI = {"SPEECH"}
# Kayıt anı yanıt anından birkaç ms sonra görünebilir (saat farkının ölçüm hatası); bu kadarı eşleşmeye dahil.
ESLESME_TOLERANSI_SN = 0.05


@dataclass(frozen=True)
class Istek:
    aday: int
    oturum_id: str
    tur: str  # "kare" | "ses"
    gonderim: float
    yanit: float
    durum: int
    sure_ms: float


@dataclass(frozen=True)
class Olay:
    oturum_id: str
    tur: str
    kayit_ani: float  # Unix sn, sunucu saati
    payload: dict


@dataclass(frozen=True)
class Gecikme:
    oturum_id: str
    olay: str
    istek_turu: str
    gecikme_ms: float
    yanit_suresi_ms: float


def istek_turu(olay: Olay) -> str | None:
    """Olayı hangi istek tamamlıyor; kareye ya da sese bağlı olmayan olay için None."""
    kapanis = olay.payload.get("closedBy")
    if olay.tur in KAMERA_OLAYLARI and kapanis == "condition":
        return "kare"
    if olay.tur in SES_OLAYLARI and kapanis == "condition":
        return "ses"
    if olay.tur == "MONITORING_GAP" and kapanis == "recovered":
        return "ses" if olay.payload.get("component") == "audio" else "kare"
    return None


def eslestir(olaylar: Iterable[Olay], istekler: list[Istek], saat_farki_sn: float = 0.0) -> list[Gecikme]:
    """Her ölçülebilir olayı, kayıt anını gönderim–yanıt aralığında içeren isteğe bağlar.

    Ses parçaları üst üste gönderilebildiği için (K-52) birden fazla istek aralığa girebilir; o zaman kayıt anından
    önceki en son gönderilen alınıyor (olayı tamamlayan en yeni parça). Eşleşmeyen olay sonuca girmiyor, sayısı
    ayrıca raporlanıyor.
    """
    gruplar = _istek_gruplari(istekler)

    sonuc = []
    for olay in olaylar:
        tur = istek_turu(olay)
        if tur is None:
            continue
        an = olay.kayit_ani - saat_farki_sn
        adaylar = [
            i for i in gruplar.get((olay.oturum_id, tur), []) if i.gonderim <= an <= i.yanit + ESLESME_TOLERANSI_SN
        ]
        if not adaylar:
            continue
        istek = adaylar[-1]
        sonuc.append(Gecikme(olay.oturum_id, olay.tur, tur, (an - istek.gonderim) * 1000, istek.sure_ms))
    return sonuc


@dataclass(frozen=True)
class SaatFarki:
    ms: float  # kullanılan düzeltme: uygun bandın ortası
    alt_ms: float
    ust_ms: float
    tutarli_olay: int  # bandın içinde kayıt anı kendi isteğinin gönderim–yanıt aralığına düşen olay


def saat_farkini_kestir(
    olaylar: Iterable[Olay],
    istekler: list[Istek],
    merkez_ms: float,
    arama_ms: int = 250,
    adim_ms: int = 1,
) -> SaatFarki | None:
    """Koşunun saat farkını (sunucu − Locust) kendi verisinden kestiriyor.

    Olay, onu tamamlayan isteğin işlenmesi sırasında yazılıyor; doğru saat farkında kayıt anı o isteğin gönderim–yanıt
    aralığına düşer. `merkez_ms ± arama_ms` aralığında her farkı deneyip en çok olayın bir isteğin aralığına düştüğü
    bandı buluyor ve ortasını alıyor: üst ucunda en hızlı olayın gecikmesi 0, alt ucunda en yavaş olayınki yanıt
    süresi. Bandın yarı genişliği düzeltmenin belirsizliği. Arama aralığı kare aralığının (500 ms) yarısını aşmıyor;
    aşsaydı olaylar komşu kareye kayarak da eşleşebilirdi.
    """
    gruplar: dict[tuple[str, str], tuple[list[float], list[float]]] = {}
    for (oturum, tur), liste in _istek_gruplari(istekler).items():
        gruplar[(oturum, tur)] = ([i.gonderim for i in liste], [i.yanit for i in liste])
    olculebilir = [(o, tur) for o in olaylar if (tur := istek_turu(o)) is not None]
    if not olculebilir:
        return None

    sayimlar = []
    for fark in range(round(merkez_ms) - arama_ms, round(merkez_ms) + arama_ms + 1, adim_ms):
        sayi = 0
        for olay, tur in olculebilir:
            gonderimler, yanitlar = gruplar.get((olay.oturum_id, tur), ([], []))
            an = olay.kayit_ani - fark / 1000
            j = bisect.bisect_right(gonderimler, an) - 1
            if j >= 0 and an <= yanitlar[j]:
                sayi += 1
        sayimlar.append((fark, sayi))
    en_cok = max(sayi for _, sayi in sayimlar)
    if en_cok == 0:
        return None
    band = [fark for fark, sayi in sayimlar if sayi == en_cok]
    return SaatFarki((band[0] + band[-1]) / 2, band[0], band[-1], en_cok)


def _istek_gruplari(istekler: list[Istek]) -> dict[tuple[str, str], list[Istek]]:
    gruplar: dict[tuple[str, str], list[Istek]] = defaultdict(list)
    for istek in istekler:
        gruplar[(istek.oturum_id, istek.tur)].append(istek)
    for liste in gruplar.values():
        liste.sort(key=lambda i: i.gonderim)
    return gruplar


def yuzdelik(degerler: list[float], q: float) -> float:
    return float(np.percentile(degerler, q)) if degerler else math.nan


def ortalama(degerler: list[float]) -> float:
    return float(np.mean(degerler)) if degerler else math.nan


# ----- Dosyalar -----


def istekleri_oku(yol: Path) -> list[Istek]:
    with open(yol, encoding="utf-8") as dosya:
        return [
            Istek(
                int(s["aday"]),
                s["oturum_id"],
                s["tur"],
                float(s["gonderim"]),
                float(s["yanit"]),
                int(s["durum"]),
                float(s["sure_ms"]),
            )
            for s in csv.DictReader(dosya)
        ]


def adaylari_oku(yol: Path) -> list[dict]:
    with open(yol, encoding="utf-8") as dosya:
        return list(csv.DictReader(dosya))


def kaynagi_oku(yol: Path | None) -> list[tuple[float, str, float, float]]:
    if yol is None or not yol.exists():
        return []
    with open(yol, encoding="utf-8") as dosya:
        return [
            (float(s["zaman"]), s["bilesen"], float(s["cpu_yuzde"]), float(s["bellek_mb"]))
            for s in csv.DictReader(dosya)
        ]


NPGSQL_ANAHTARLARI = {
    "host": "host",
    "server": "host",
    "port": "port",
    "database": "dbname",
    "username": "user",
    "user id": "user",
    "userid": "user",
    "password": "password",
    "ssl mode": "sslmode",
    "sslmode": "sslmode",
}


def libpq_baglantisi(baglanti: str) -> str:
    """API'deki Npgsql biçimini (`Host=x;Port=5432;Database=y;Username=z;Password=w`) psycopg'nin anladığı biçime
    çeviriyor; zaten libpq biçimindeyse (ya da postgresql:// adresiyse) olduğu gibi bırakıyor."""
    if ";" not in baglanti:
        return baglanti
    parcalar = []
    for parca in baglanti.split(";"):
        if "=" not in parca:
            continue
        anahtar, deger = parca.split("=", 1)
        libpq = NPGSQL_ANAHTARLARI.get(anahtar.strip().lower())
        if libpq:
            deger = deger.strip().replace("\\", "\\\\").replace("'", "\\'")
            parcalar.append(f"{libpq}='{deger}'")
    return " ".join(parcalar)


def veritabanindan_olaylar(baglanti: str) -> Callable[[list[str]], list[Olay]]:
    """Olayları yalnızca okuyarak getiren işlev (psycopg). Analiz başka bir şey yazmıyor."""
    import psycopg

    baglanti = libpq_baglantisi(baglanti)

    def getir(oturumlar: list[str]) -> list[Olay]:
        if not oturumlar:
            return []
        with psycopg.connect(baglanti) as bag:
            bag.read_only = True
            satirlar = bag.execute(
                "select exam_session_id::text, type, received_at, payload from events "
                "where exam_session_id = any(%s::uuid[])",
                (oturumlar,),
            ).fetchall()
        return [
            Olay(oturum, tur, kayit.timestamp(), payload if isinstance(payload, dict) else json.loads(payload or "{}"))
            for oturum, tur, kayit, payload in satirlar
        ]

    return getir


# ----- Koşu ve koşul özetleri -----


def kosuyu_ozetle(
    klasor: Path,
    olay_getir: Callable[[list[str]], list[Olay]],
    kaynak: list[tuple[float, str, float, float]],
    saat_farki_sn: float,
    saat_farki_kosu_basina: bool = False,
) -> tuple[dict, list[Gecikme]]:
    kosu = json.loads((klasor / "kosu.json").read_text(encoding="utf-8"))
    olcum = json.loads((klasor / "olcum.json").read_text(encoding="utf-8"))
    bas, bitis = olcum["olcum_baslangic"], olcum["olcum_bitis"]
    adaylar = adaylari_oku(klasor / "adaylar.csv")
    istekler = [i for i in istekleri_oku(klasor / "istekler.csv") if bas <= i.gonderim < bitis]
    oturumlar = sorted({a["oturum_id"] for a in adaylar if a.get("oturum_id")})
    tum_olaylar = olay_getir(oturumlar)

    kestirim = None
    if saat_farki_kosu_basina:
        # Kestirim için pencere kenarlarında 1 sn pay: ölçülen fark birkaç yüz ms yanlış olsa da olay kaçmasın.
        kenar = [o for o in tum_olaylar if bas - 1 <= o.kayit_ani - saat_farki_sn < bitis + 1]
        kestirim = saat_farkini_kestir(kenar, istekler, saat_farki_sn * 1000)
        if kestirim:
            saat_farki_sn = kestirim.ms / 1000
    olaylar = [o for o in tum_olaylar if bas <= o.kayit_ani - saat_farki_sn < bitis]
    gecikmeler = eslestir(olaylar, istekler, saat_farki_sn)
    olculebilir = sum(istek_turu(o) is not None for o in olaylar)

    kareler = [i for i in istekler if i.tur == "kare"]
    tik = sum(int(a["tik"] or 0) for a in adaylar if a.get("tik"))
    kabul = sum(i.durum == 202 for i in kareler)
    analiz_edilemeyen = sum(
        int(o.payload.get("failedFrames") or 0)
        for o in olaylar
        if o.tur == "MONITORING_GAP" and o.payload.get("component", "camera") == "camera"
    )
    degerler = [g.gecikme_ms for g in gecikmeler]
    kare_sureleri = [i.sure_ms for i in kareler if i.durum == 202]

    ozet = {
        "kosu": kosu["ad"],
        "sira": kosu["sira"],
        "aday": kosu["aday"],
        "kare_hizi": kosu["kare_hizi"],
        "tekrar": kosu["tekrar"],
        "hazir": olcum["hazir"],
        "basarisiz": olcum["basarisiz"],
        "saat_farki_ms": saat_farki_sn * 1000,
        "saat_farki_alt_ms": kestirim.alt_ms if kestirim else math.nan,
        "saat_farki_ust_ms": kestirim.ust_ms if kestirim else math.nan,
        "olculebilir_olay": olculebilir,
        "eslesen_olay": len(gecikmeler),
        "gecikme_ort_ms": ortalama(degerler),
        "gecikme_medyan_ms": yuzdelik(degerler, 50),
        "gecikme_p95_ms": yuzdelik(degerler, 95),
        "tik": tik,
        "gonderilen_kare": len(kareler),
        "kabul_edilen_kare": kabul,
        "reddedilen_kare": len(kareler) - kabul,
        "atlanan_kare": max(0, tik - len(kareler)),
        "analiz_edilemeyen_kare": analiz_edilemeyen,
        "islenemeyen_oran": (tik - kabul + analiz_edilemeyen) / tik if tik else math.nan,
        "kare_yanit_ort_ms": ortalama(kare_sureleri),
        "kare_yanit_p95_ms": yuzdelik(kare_sureleri, 95),
    }
    for bilesen in ("api", "vision", "postgres", "sistem"):
        satirlar = [s for s in kaynak if s[1] == bilesen and bas <= s[0] - saat_farki_sn < bitis]
        ozet[f"{bilesen}_cpu_ort"] = ortalama([s[2] for s in satirlar])
        ozet[f"{bilesen}_cpu_maks"] = max((s[2] for s in satirlar), default=math.nan)
        ozet[f"{bilesen}_bellek_maks_mb"] = max((s[3] for s in satirlar), default=math.nan)
    return ozet, gecikmeler


def kosullari_ozetle(kosular: list[dict], gecikmeler: dict[str, list[Gecikme]]) -> list[dict]:
    """Koşul başına: tekrarların ortalaması (ve standart sapması) ile bütün olayların birleşik p95'i."""
    gruplar: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for kosu in kosular:
        gruplar[(kosu["aday"], kosu["kare_hizi"])].append(kosu)
    sonuc = []
    for (aday, kare), liste in sorted(gruplar.items()):
        tum = [g.gecikme_ms for k in liste for g in gecikmeler.get(k["kosu"], [])]

        def ort(alan: str, liste=liste) -> float:
            return ortalama([k[alan] for k in liste if not math.isnan(k[alan])])

        def ss(alan: str, liste=liste) -> float:
            degerler = [k[alan] for k in liste if not math.isnan(k[alan])]
            return float(np.std(degerler, ddof=1)) if len(degerler) > 1 else math.nan

        sonuc.append(
            {
                "aday": aday,
                "kare_hizi": kare,
                "tekrar_sayisi": len(liste),
                "olay_sayisi": len(tum),
                "gecikme_ort_ms": ort("gecikme_ort_ms"),
                "gecikme_ort_ss_ms": ss("gecikme_ort_ms"),
                "gecikme_p95_ms": ort("gecikme_p95_ms"),
                "gecikme_p95_ss_ms": ss("gecikme_p95_ms"),
                "gecikme_birlesik_p95_ms": yuzdelik(tum, 95),
                "islenemeyen_oran": ort("islenemeyen_oran"),
                "kare_yanit_p95_ms": ort("kare_yanit_p95_ms"),
                "api_cpu_ort": ort("api_cpu_ort"),
                "vision_cpu_ort": ort("vision_cpu_ort"),
                "postgres_cpu_ort": ort("postgres_cpu_ort"),
                "api_bellek_maks_mb": ort("api_bellek_maks_mb"),
                "vision_bellek_maks_mb": ort("vision_bellek_maks_mb"),
            }
        )
    return sonuc


def kruskal_wallis(kosular: list[dict], olcutler: Iterable[str] = ("gecikme_ort_ms", "gecikme_p95_ms")) -> list[dict]:
    """Tekrar düzeyinde (her koşu bir gözlem) Kruskal–Wallis.

    Tek tek olayların gecikmeleri bağımsız değil (aynı koşu, aynı sunucu yükü); gözlem birimi koşu. Karşılaştırmalar:
    her kare hızında aday sayıları (10/25/50), her aday sayısında kare hızları (1/2) ve altı koşulun hepsi.
    """
    sonuc = []

    def test(karsilastirma: str, olcut: str, gruplar: dict) -> None:
        orneklem = {ad: [d for d in degerler if not math.isnan(d)] for ad, degerler in gruplar.items()}
        dolu = {ad: d for ad, d in orneklem.items() if d}
        satir = {
            "karsilastirma": karsilastirma,
            "olcut": olcut,
            "gruplar": "; ".join(f"{ad} (n={len(d)})" for ad, d in dolu.items()),
            "H": math.nan,
            "p": math.nan,
        }
        degerlerin_hepsi = [x for d in dolu.values() for x in d]
        if len(dolu) >= 2 and len(set(degerlerin_hepsi)) > 1:
            h, p = stats.kruskal(*dolu.values())
            satir["H"], satir["p"] = float(h), float(p)
        sonuc.append(satir)

    adaylar = sorted({k["aday"] for k in kosular})
    kareler = sorted({k["kare_hizi"] for k in kosular})
    for olcut in olcutler:
        for kare in kareler:
            test(
                f"{kare} kare/sn: aday sayısı",
                olcut,
                {
                    f"{a} aday": [k[olcut] for k in kosular if k["aday"] == a and k["kare_hizi"] == kare]
                    for a in adaylar
                },
            )
        for aday in adaylar:
            test(
                f"{aday} aday: kare hızı",
                olcut,
                {
                    f"{h} kare/sn": [k[olcut] for k in kosular if k["aday"] == aday and k["kare_hizi"] == h]
                    for h in kareler
                },
            )
        test(
            "altı koşul",
            olcut,
            {
                f"{a}/{h}": [k[olcut] for k in kosular if k["aday"] == a and k["kare_hizi"] == h]
                for a in adaylar
                for h in kareler
            },
        )
    return sonuc


# ----- Çıktılar -----


def csv_yaz(yol: Path, satirlar: list[dict]) -> None:
    if not satirlar:
        return
    with open(yol, "w", newline="", encoding="utf-8") as dosya:
        yazici = csv.DictWriter(dosya, fieldnames=list(satirlar[0]))
        yazici.writeheader()
        for satir in satirlar:
            yazici.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in satir.items()})


def grafikleri_ciz(kosular: list[dict], klasor: Path) -> list[Path]:
    """Koşul başına kutu grafikleri (her nokta bir koşu). Renk yalnızca kare hızını ayırıyor; etiketler metinde."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    adaylar = sorted({k["aday"] for k in kosular})
    kareler = sorted({k["kare_hizi"] for k in kosular})
    renkler = {1: "#2f6db3", 2: "#c8702a"}
    cizilen = []
    basliklar = {
        "gecikme_ort_ms": ("Olay işleme gecikmesi, koşu ortalaması", "Gecikme (ms)"),
        "gecikme_p95_ms": ("Olay işleme gecikmesi, koşu 95. yüzdeliği", "Gecikme (ms)"),
        "islenemeyen_oran": ("İşlenemeyen kare oranı", "Oran"),
        "vision_cpu_ort": ("Görüntü servisi işlemci kullanımı, koşu ortalaması", "İşlemci (%, 100 = 1 çekirdek)"),
        "api_cpu_ort": ("API işlemci kullanımı, koşu ortalaması", "İşlemci (%, 100 = 1 çekirdek)"),
    }
    for alan, (baslik, eksen) in basliklar.items():
        veriler, konumlar, etiketler, boyalar = [], [], [], []
        for i, aday in enumerate(adaylar):
            for j, kare in enumerate(kareler):
                degerler = [
                    k[alan] for k in kosular if k["aday"] == aday and k["kare_hizi"] == kare and not math.isnan(k[alan])
                ]
                veriler.append(degerler)
                konumlar.append(i * (len(kareler) + 1) + j)
                etiketler.append(f"{aday} aday\n{kare} kare/sn")
                boyalar.append(renkler.get(kare, "#555555"))
        if not any(veriler):
            continue
        sekil, eksen_ = plt.subplots(figsize=(8, 4.5), dpi=150)
        for veri, konum, renk in zip(veriler, konumlar, boyalar, strict=True):
            if not veri:
                continue
            eksen_.boxplot([veri], positions=[konum], widths=0.6, patch_artist=True,
                           boxprops={"facecolor": renk + "33", "edgecolor": renk},
                           medianprops={"color": renk, "linewidth": 2},
                           whiskerprops={"color": renk}, capprops={"color": renk}, showfliers=False)  # fmt: skip
            eksen_.scatter(np.full(len(veri), konum) + np.linspace(-0.15, 0.15, len(veri)), veri, s=10, color=renk)
        eksen_.set_xticks(konumlar, etiketler, fontsize=8)
        eksen_.set_title(baslik, fontsize=11, loc="left")
        eksen_.set_ylabel(eksen)
        eksen_.grid(axis="y", color="#dddddd", linewidth=0.6)
        eksen_.spines[["top", "right"]].set_visible(False)
        eksen_.set_ylim(bottom=0)
        sekil.tight_layout()
        yol = klasor / f"{alan}.png"
        sekil.savefig(yol)
        plt.close(sekil)
        cizilen.append(yol)
    return cizilen


def saat_farki_grafigi(kosular: list[dict], klasor: Path) -> Path | None:
    """Koşu sırasına göre kestirilen saat farkı ve uygun bandı (yalnızca koşu başına kestirimde)."""
    sirali = sorted((k for k in kosular if not math.isnan(k["saat_farki_alt_ms"])), key=lambda k: k["sira"])
    if not sirali:
        return None
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sira = [k["sira"] for k in sirali]
    sekil, eksen = plt.subplots(figsize=(8, 3.5), dpi=150)
    eksen.fill_between(sira, [k["saat_farki_alt_ms"] for k in sirali], [k["saat_farki_ust_ms"] for k in sirali],
                       color="#2f6db3", alpha=0.2, linewidth=0, label="uygun band")  # fmt: skip
    eksen.plot(sira, [k["saat_farki_ms"] for k in sirali], color="#2f6db3", linewidth=1.5, label="kullanılan (orta)")
    eksen.set_title("Saat farkı (sunucu − Locust), koşu başına kestirim", fontsize=11, loc="left")
    eksen.set_xlabel("Koşu sırası")
    eksen.set_ylabel("ms")
    eksen.grid(axis="y", color="#dddddd", linewidth=0.6)
    eksen.spines[["top", "right"]].set_visible(False)
    eksen.legend(frameon=False, fontsize=8)
    sekil.tight_layout()
    yol = klasor / "saat_farki.png"
    sekil.savefig(yol)
    plt.close(sekil)
    return yol


def md_tablo(satirlar: list[dict], alanlar: list[tuple[str, str]]) -> str:
    def bicim(deger) -> str:
        if isinstance(deger, float):
            return "—" if math.isnan(deger) else f"{deger:.4g}" if abs(deger) < 1 else f"{deger:.1f}"
        return str(deger)

    bas = "| " + " | ".join(b for _, b in alanlar) + " |"
    cizgi = "|" + "---|" * len(alanlar)
    govde = ["| " + " | ".join(bicim(s[a]) for a, _ in alanlar) + " |" for s in satirlar]
    return "\n".join([bas, cizgi, *govde])


def analiz_et(
    sonuclar: Path,
    olay_getir: Callable[[list[str]], list[Olay]],
    kaynak_yolu: Path | None = None,
    saat_farki_ms: float = 0.0,
    cikti: Path | None = None,
    saat_farki_kosu_basina: bool = False,
) -> dict:
    cikti = cikti or sonuclar / "analiz"
    cikti.mkdir(parents=True, exist_ok=True)
    kaynak = kaynagi_oku(kaynak_yolu)
    kosular, tum_gecikmeler = [], {}
    for klasor in sorted(p for p in sonuclar.iterdir() if (p / "kosu.json").exists() and (p / "olcum.json").exists()):
        ozet, gecikmeler = kosuyu_ozetle(klasor, olay_getir, kaynak, saat_farki_ms / 1000, saat_farki_kosu_basina)
        kosular.append(ozet)
        tum_gecikmeler[ozet["kosu"]] = gecikmeler
    if not kosular:
        raise SystemExit(f"{sonuclar} içinde tamamlanmış koşu yok (kosu.json + olcum.json).")

    kosullar = kosullari_ozetle(kosular, tum_gecikmeler)
    testler = kruskal_wallis(kosular)
    csv_yaz(cikti / "kosular.csv", kosular)
    csv_yaz(cikti / "kosullar.csv", kosullar)
    csv_yaz(cikti / "kruskal_wallis.csv", testler)
    csv_yaz(
        cikti / "gecikmeler.csv",
        [{"kosu": k, **g.__dict__} for k, liste in tum_gecikmeler.items() for g in liste],
    )
    grafikler = grafikleri_ciz(kosular, cikti)
    if saat_farki_kosu_basina and (grafik := saat_farki_grafigi(kosular, cikti)):
        grafikler.append(grafik)

    if saat_farki_kosu_basina:
        farklar = [k["saat_farki_ms"] for k in kosular]
        yari = [(k["saat_farki_ust_ms"] - k["saat_farki_alt_ms"]) / 2 for k in kosular
                if not math.isnan(k["saat_farki_alt_ms"])]  # fmt: skip
        saat_metni = (
            f"saat farkı koşu başına veriden kestirildi: {min(farklar):.0f}–{max(farklar):.0f} ms "
            f"(belirsizlik ± en çok {max(yari, default=math.nan):.0f} ms; arama merkezi {saat_farki_ms} ms)"
        )
    else:
        saat_metni = f"saat farkı düzeltmesi: {saat_farki_ms} ms"
    olculebilir = sum(k["olculebilir_olay"] for k in kosular)
    eslesen = sum(k["eslesen_olay"] for k in kosular)

    metin = [
        "# Deney 3 (H3) sonuçları",
        "",
        f"Koşu: {len(kosular)} · {saat_metni} · eşleşen olay: {eslesen} / {olculebilir}",
        "",
        "## Koşul özeti (tekrarların ortalaması)",
        "",
        md_tablo(
            kosullar,
            [
                ("aday", "Aday"),
                ("kare_hizi", "Kare/sn"),
                ("tekrar_sayisi", "Tekrar"),
                ("olay_sayisi", "Olay"),
                ("gecikme_ort_ms", "Ort. gecikme (ms)"),
                ("gecikme_p95_ms", "p95 gecikme (ms)"),
                ("gecikme_birlesik_p95_ms", "Birleşik p95 (ms)"),
                ("islenemeyen_oran", "İşlenemeyen oran"),
                ("vision_cpu_ort", "Vision CPU (%)"),
                ("api_cpu_ort", "API CPU (%)"),
                ("vision_bellek_maks_mb", "Vision bellek (MB)"),
            ],
        ),
        "",
        "## Kruskal–Wallis (gözlem birimi koşu)",
        "",
        md_tablo(
            testler,
            [("karsilastirma", "Karşılaştırma"), ("olcut", "Ölçüt"), ("gruplar", "Gruplar"), ("H", "H"), ("p", "p")],
        ),
        "",
        "## Grafikler",
        "",
        *[f"![{g.stem}]({g.name})" for g in grafikler],
        "",
    ]
    (cikti / "ozet.md").write_text("\n".join(metin), encoding="utf-8")
    return {"kosular": kosular, "kosullar": kosullar, "testler": testler, "cikti": cikti}


def main(argv: list[str] | None = None) -> None:
    ayristirici = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayristirici.add_argument("--sonuclar", type=Path, default=Path(__file__).parent / "sonuclar")
    ayristirici.add_argument("--kaynak", type=Path, help="kaynak_izle.py çıktısı")
    ayristirici.add_argument("--saat-farki-ms", type=float, default=0.0, help="sunucu saati − Locust saati (ms)")
    ayristirici.add_argument(
        "--saat-farki-kosu",
        action="store_true",
        help="saat farkını her koşu için verisinden kestir (--saat-farki-ms arama merkezi olur)",
    )
    ayristirici.add_argument("--cikti", type=Path)
    arg = ayristirici.parse_args(argv)

    baglanti = os.environ.get("DENEY3_DB")
    if not baglanti:
        raise SystemExit("DENEY3_DB ortam değişkeni tanımlı değil (PostgreSQL bağlantısı, yalnızca okuma).")
    sonuc = analiz_et(
        arg.sonuclar,
        veritabanindan_olaylar(baglanti),
        arg.kaynak,
        arg.saat_farki_ms,
        arg.cikti,
        arg.saat_farki_kosu,
    )
    print(f"Sonuçlar: {sonuc['cikti']}")


if __name__ == "__main__":
    main()
