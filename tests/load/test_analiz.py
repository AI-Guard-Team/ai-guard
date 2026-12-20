from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pytest

import analiz
from analiz import Istek, Olay


def _kare(oturum: str, gonderim: float, yanit: float, durum: int = 202, tur: str = "kare") -> Istek:
    return Istek(1, oturum, tur, gonderim, yanit, durum, (yanit - gonderim) * 1000)


@pytest.mark.parametrize(
    "tur, payload, beklenen",
    [
        ("PHONE", {"closedBy": "condition"}, "kare"),
        ("FACE_MISSING", {"closedBy": "stale"}, None),  # temizlik turunun yazdığı: kareye bağlı değil
        ("GAZE_AWAY", {"closedBy": "sessionEnd"}, None),
        ("SPEECH", {"closedBy": "condition"}, "ses"),
        ("MONITORING_GAP", {"closedBy": "recovered", "component": "audio"}, "ses"),
        ("MONITORING_GAP", {"closedBy": "recovered", "component": "camera"}, "kare"),
        ("MONITORING_GAP", {"closedBy": "stale", "component": "camera"}, None),
        ("TAB_BLUR", {}, None),
    ],
)
def test_istek_turu(tur: str, payload: dict, beklenen: str | None) -> None:
    assert analiz.istek_turu(Olay("o1", tur, 0.0, payload)) == beklenen


def test_olay_kayit_anini_iceren_kareyle_eslesiyor() -> None:
    istekler = [_kare("o1", 10.0, 10.08), _kare("o1", 11.0, 11.12), _kare("o2", 11.0, 11.05)]
    olay = Olay("o1", "PHONE", 11.09, {"closedBy": "condition"})

    [gecikme] = analiz.eslestir([olay], istekler)

    assert gecikme.gecikme_ms == pytest.approx(90)
    assert gecikme.yanit_suresi_ms == pytest.approx(120)


def test_saat_farki_duzeltiliyor() -> None:
    # Sunucu saati Locust'tan 2 sn ileride: kayıt anı 13,09 → Locust saatiyle 11,09.
    olay = Olay("o1", "PHONE", 13.09, {"closedBy": "condition"})
    [gecikme] = analiz.eslestir([olay], [_kare("o1", 11.0, 11.12)], saat_farki_sn=2.0)
    assert gecikme.gecikme_ms == pytest.approx(90)
    assert analiz.eslestir([olay], [_kare("o1", 11.0, 11.12)]) == []  # düzeltmesiz eşleşmiyor


def test_ust_uste_ses_parcalarinda_en_yenisi_seciliyor() -> None:
    istekler = [_kare("o1", 5.0, 6.5, tur="ses"), _kare("o1", 6.0, 6.3, tur="ses")]
    [gecikme] = analiz.eslestir([Olay("o1", "SPEECH", 6.2, {"closedBy": "condition"})], istekler)
    assert gecikme.gecikme_ms == pytest.approx(200)


def test_kareye_bagli_olmayan_ve_disarida_kalan_olay_sayilmiyor() -> None:
    istekler = [_kare("o1", 10.0, 10.1)]
    olaylar = [
        Olay("o1", "PHONE", 10.5, {"closedBy": "condition"}),  # hiçbir isteğin içinde değil
        Olay("o1", "PHONE", 10.05, {"closedBy": "stale"}),
        Olay("o1", "SPEECH", 10.05, {"closedBy": "condition"}),  # ses isteği yok
    ]
    assert analiz.eslestir(olaylar, istekler) == []


def _kayan_saatli_kosu(gercek_fark_ms: float) -> tuple[list[Olay], list[Istek]]:
    """Saniyede 1 kare, yanıt 120 ms; olaylar gönderimden 20–100 ms sonra yazılıyor, sunucu saati gercek_fark_ms ileride."""
    istekler, olaylar = [], []
    for i in range(40):
        gonderim = 100.0 + i
        istekler.append(_kare("o1", gonderim, gonderim + 0.12))
        if i % 2 == 0:
            gecikme = 0.02 + (i % 5) * 0.02  # 20, 60, 100, 40, 80 ms ...
            olaylar.append(Olay("o1", "PHONE", gonderim + gecikme + gercek_fark_ms / 1000, {"closedBy": "condition"}))
    return olaylar, istekler


def test_saat_farki_kosunun_verisinden_kestiriliyor() -> None:
    olaylar, istekler = _kayan_saatli_kosu(70)

    # Ölçülen fark 120 ms: tek düzeltmeyle en hızlı olaylar bir önceki yanıt ile sonraki gönderim arasına düşüyor.
    assert len(analiz.eslestir(olaylar, istekler, 0.12)) < len(olaylar)

    kestirim = analiz.saat_farkini_kestir(olaylar, istekler, merkez_ms=120)

    # Uygun band: üst uç 70 + 20 (en hızlı olay 0 ms), alt uç 70 − 20 (en yavaşı yanıt anında); orta gerçek fark.
    # (Uçlar 1 ms'lik ızgarada; kayan nokta yuvarlaması ucu 1 ms kaydırabilir.)
    assert kestirim.alt_ms == pytest.approx(50, abs=1) and kestirim.ust_ms == pytest.approx(90, abs=1)
    assert kestirim.ms == pytest.approx(70, abs=1)
    assert kestirim.tutarli_olay == len(olaylar)
    gecikmeler = analiz.eslestir(olaylar, istekler, kestirim.ms / 1000)
    assert len(gecikmeler) == len(olaylar)
    assert sorted({round(g.gecikme_ms, -1) for g in gecikmeler}) == [20, 40, 60, 80, 100]


def test_olculebilir_olay_yoksa_saat_farki_kestirilmiyor() -> None:
    assert analiz.saat_farkini_kestir([Olay("o1", "TAB_BLUR", 1.0, {})], [_kare("o1", 0.9, 1.1)], 0) is None


def test_kruskal_wallis_gozlem_birimi_kosu() -> None:
    kosular = [
        {"aday": a, "kare_hizi": h, "gecikme_ort_ms": a * 2.0 + t, "gecikme_p95_ms": math.nan}
        for a in (10, 25, 50)
        for h in (1, 2)
        for t in range(5)
    ]
    testler = analiz.kruskal_wallis(kosular)

    aday_karsilastirmasi = next(
        t for t in testler if t["karsilastirma"] == "1 kare/sn: aday sayısı" and t["olcut"] == "gecikme_ort_ms"
    )
    assert aday_karsilastirmasi["p"] < 0.01
    assert "10 aday (n=5)" in aday_karsilastirmasi["gruplar"]
    kare_karsilastirmasi = next(
        t for t in testler if t["karsilastirma"] == "10 aday: kare hızı" and t["olcut"] == "gecikme_ort_ms"
    )
    assert kare_karsilastirmasi["p"] == pytest.approx(1.0)
    # Veri yoksa test yapılmıyor, hata da vermiyor.
    assert all(math.isnan(t["H"]) for t in testler if t["olcut"] == "gecikme_p95_ms")


def _kosu_klasoru(kok: Path, ad: str, aday: int, kare: int, tekrar: int, gecikme: float) -> None:
    klasor = kok / ad
    klasor.mkdir(parents=True)
    kosu = {"ad": ad, "sira": tekrar, "aday": aday, "kare_hizi": kare, "tekrar": tekrar}
    (klasor / "kosu.json").write_text(json.dumps(kosu), encoding="utf-8")
    olcum = {"olcum_baslangic": 100.0, "olcum_bitis": 110.0, "hazir": aday, "basarisiz": 0}
    (klasor / "olcum.json").write_text(json.dumps(olcum), encoding="utf-8")
    with open(klasor / "adaylar.csv", "w", newline="", encoding="utf-8") as dosya:
        yazici = csv.writer(dosya)
        yazici.writerow(["sira", "eposta", "video", "oturum_id", "tik", "gonderilen_kare", "hata", "teslim_hatasi"])
        yazici.writerow([1, "deney01@aiguard.local", "P01", f"{ad}-o1", 10, 9, "", ""])
    with open(klasor / "istekler.csv", "w", newline="", encoding="utf-8") as dosya:
        yazici = csv.writer(dosya)
        yazici.writerow(["aday", "oturum_id", "tur", "gonderim", "yanit", "durum", "sure_ms"])
        for i in range(9):
            durum = 503 if i == 8 else 202
            yazici.writerow([1, f"{ad}-o1", "kare", 100.0 + i, 100.0 + i + gecikme / 1000 + 0.01, durum, gecikme + 10])
        yazici.writerow([1, f"{ad}-o1", "kare", 99.0, 99.1, 202, 100])  # ölçüm penceresinden önce


def test_analiz_bastan_sona(tmp_path: Path) -> None:
    sonuclar = tmp_path / "sonuclar"
    for t, gecikme in enumerate((80.0, 90.0), start=1):
        _kosu_klasoru(sonuclar, f"0{t}_a10_k1_t0{t}", 10, 1, t, gecikme)
    _kosu_klasoru(sonuclar, "03_a50_k1_t01", 50, 1, 1, 400.0)

    def olay_getir(oturumlar: list[str]) -> list[Olay]:
        gecikmeler = {"01_a10_k1_t01": 80, "02_a10_k1_t02": 90, "03_a50_k1_t01": 400}
        olaylar = []
        for oturum in oturumlar:
            ms = gecikmeler[oturum.removesuffix("-o1")] / 1000
            olaylar += [
                Olay(oturum, "PHONE", 102.0 + ms, {"closedBy": "condition"}),
                Olay(oturum, "FACE_MISSING", 105.0 + ms, {"closedBy": "condition"}),
                Olay(
                    oturum,
                    "MONITORING_GAP",
                    106.0 + ms,
                    {"closedBy": "recovered", "component": "camera", "failedFrames": 1},
                ),
                Olay(oturum, "PHONE", 120.0, {"closedBy": "condition"}),  # pencere dışında
            ]
        return olaylar

    kaynak = tmp_path / "kaynak.csv"
    kaynak.write_text(
        "zaman,bilesen,cpu_yuzde,bellek_mb\n101,vision,150,900\n105,vision,250,950\n130,vision,999,999\n",
        encoding="utf-8",
    )

    sonuc = analiz.analiz_et(sonuclar, olay_getir, kaynak)

    birinci = next(k for k in sonuc["kosular"] if k["kosu"] == "01_a10_k1_t01")
    assert birinci["eslesen_olay"] == birinci["olculebilir_olay"] == 3
    assert birinci["gecikme_ort_ms"] == pytest.approx(80)
    assert (birinci["tik"], birinci["gonderilen_kare"], birinci["kabul_edilen_kare"]) == (10, 9, 8)
    # (10 tik − 8 kabul + 1 analiz edilemeyen) / 10
    assert birinci["islenemeyen_oran"] == pytest.approx(0.3)
    assert birinci["vision_cpu_ort"] == pytest.approx(200)
    assert birinci["vision_bellek_maks_mb"] == pytest.approx(950)

    on_aday = next(k for k in sonuc["kosullar"] if k["aday"] == 10)
    assert on_aday["tekrar_sayisi"] == 2 and on_aday["olay_sayisi"] == 6
    assert on_aday["gecikme_ort_ms"] == pytest.approx(85)

    cikti = sonuc["cikti"]
    for dosya in ("kosular.csv", "kosullar.csv", "kruskal_wallis.csv", "gecikmeler.csv", "ozet.md",
                  "gecikme_ort_ms.png"):  # fmt: skip
        assert (cikti / dosya).exists(), dosya
    ozet = (cikti / "ozet.md").read_text(encoding="utf-8")
    assert "| 50 | 1 |" in ozet
    # Kruskal–Wallis satırları tablonun sütun sayısını bozmuyor (gruplar "|" ile ayrılmıyor).
    kw = [s for s in ozet.splitlines() if s.startswith("| altı koşul")]
    assert kw and all(s.count("|") == 6 for s in kw)


def test_analiz_saat_farkini_kosu_basina_kestiriyor(tmp_path: Path) -> None:
    sonuclar = tmp_path / "sonuclar"
    _kosu_klasoru(sonuclar, "01_a10_k1_t01", 10, 1, 1, 80.0)

    def olay_getir(oturumlar: list[str]) -> list[Olay]:
        # Sunucu saati 60 ms ileride, olaylar gönderimden 80 ms sonra; yanıt 90 ms.
        return [Olay(oturumlar[0], "PHONE", 100.0 + i + 0.14, {"closedBy": "condition"}) for i in (2, 4, 6)]

    # Ölçülen fark 200 ms (yanlış): tek düzeltmeyle hiçbir olay eşleşmiyor.
    sabit = analiz.analiz_et(sonuclar, olay_getir, saat_farki_ms=200, cikti=tmp_path / "sabit")
    assert sabit["kosular"][0]["eslesen_olay"] == 0

    sonuc = analiz.analiz_et(sonuclar, olay_getir, saat_farki_ms=200, saat_farki_kosu_basina=True)

    kosu = sonuc["kosular"][0]
    assert kosu["eslesen_olay"] == kosu["olculebilir_olay"] == 3
    # Tek gecikme değeri olduğundan band geniş (50–140 ms); gerçek fark (60) bandın içinde.
    assert kosu["saat_farki_alt_ms"] == pytest.approx(50, abs=1) and kosu["saat_farki_ust_ms"] == pytest.approx(
        140, abs=1
    )
    assert kosu["saat_farki_ms"] == pytest.approx(95, abs=1)
    assert (sonuc["cikti"] / "saat_farki.png").exists()
    assert "koşu başına veriden kestirildi" in (sonuc["cikti"] / "ozet.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "girdi, beklenen",
    [
        (
            "Host=localhost;Port=5432;Database=aiguard;Username=okuyucu;Password=a'b",
            "host='localhost' port='5432' dbname='aiguard' user='okuyucu' password='a\\'b'",
        ),
        ("postgresql://okuyucu@sunucu/aiguard", "postgresql://okuyucu@sunucu/aiguard"),
        ("host=localhost dbname=aiguard", "host=localhost dbname=aiguard"),
    ],
)
def test_npgsql_baglantisi_ceviriliyor(girdi: str, beklenen: str) -> None:
    assert analiz.libpq_baglantisi(girdi) == beklenen


def test_tamamlanmis_kosu_yoksa_aciklamayla_duruyor(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="tamamlanmış koşu yok"):
        analiz.analiz_et(tmp_path, lambda oturumlar: [])
