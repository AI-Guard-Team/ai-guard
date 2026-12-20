from __future__ import annotations

import pytest

import zamanlama


def test_ayni_videoyu_paylasan_adaylar_kaymali_basliyor() -> None:
    # 10 video: aday 1–10 baştan, 11–20 30. saniyeden, 41–50 120. saniyeden.
    assert zamanlama.baslangic_karesi(1, 10, 2) == 0
    assert zamanlama.baslangic_karesi(10, 10, 2) == 0
    assert zamanlama.baslangic_karesi(11, 10, 2) == 60
    assert zamanlama.baslangic_karesi(50, 10, 1) == 120


def test_bellege_alinacak_sure() -> None:
    assert zamanlama.gerekli_sure_sn(50, 10, 300) == 4 * 30 + 300 + 10
    assert zamanlama.gerekli_sure_sn(10, 10, 300) == 310
    assert zamanlama.gerekli_sure_sn(3, 10, 300) == 310


@pytest.mark.parametrize(
    "simdi, beklenen",
    [
        (0.2, 1),  # yanıt tikten önce geldi: sıradaki tik
        (0.999, 1),
        (1.0, 2),  # tam tik anında: o tik geçti sayılıyor (tarayıcıda zamanlayıcı ateşlenmiş, kare yoldaydı)
        (2.7, 3),  # iki tik geçti: biri atlandı
    ],
)
def test_sonraki_tik(simdi: float, beklenen: int) -> None:
    assert zamanlama.sonraki_tik(0.0, 1.0, simdi) == beklenen


def test_tik_sayisi() -> None:
    assert zamanlama.tik_sayisi(0.0, 0.5, 300.0) == 600
    assert zamanlama.tik_sayisi(0.3, 1.0, 300.0) == 300
    assert zamanlama.tik_sayisi(10.0, 1.0, 5.0) == 0
