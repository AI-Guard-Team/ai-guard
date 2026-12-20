"""Deney 3 (A6, H3): eşzamanlı sanal adaylarla olay işleme gecikmesi.

Her sanal aday tarayıcıdaki aday gibi sınava girer (giriş → oturum → rıza → ajansız devam → yüz doğrulama), bütün
adaylar hazır olunca aynı anda `--olcum-sn` boyunca kayıtlı videosundan kare (`--kare-hizi`) ve 1 sn'lik ses parçası
gönderir, oturumu 10 sn'de bir yoklar, sonra teslim eder. Her kare ve ses isteğinin gönderim ve yanıt anı
`istekler.csv`'ye yazılır; gecikmeyi analiz.py olayların veritabanındaki kayıt anıyla eşleştirerek hesaplar.

Tek koşu (kosu.py bunu 60 kez çağırıyor):

    locust -f locustfile.py --headless -u 25 -r 5 --host http://SUNUCU:8080 \
        --sinav-id <id> --kare-hizi 2 --videolar D:/deney2/videolar --cikti sonuclar/01_a25_k2_t01

Locust tek süreçle çalışmalı (--processes kullanmayın): adayların "hepsi hazır" eşiği süreç içinde tutuluyor.
"""

from __future__ import annotations

import contextlib
import csv
import itertools
import json
import logging
import random
import time
from dataclasses import dataclass, field
from pathlib import Path

import gevent
import requests
from gevent.event import Event
from locust import HttpUser, events, task
from locust.clients import HttpSession
from locust.exception import StopUser

import deney
import kaynak
import zamanlama
from istemci import ApiHatasi, Istemci

# Tarayıcının oturum yoklama aralığı (web/src/api/sessions.ts SESSION_POLL_MS) ve ses parçası (AUDIO_CHUNK_MS).
YOKLAMA_SN = 10.0
SES_ARALIGI_SN = 1.0
DOGRULAMA_KARESI = 3
DOGRULAMA_DENEME = 3


@dataclass
class KosuDurumu:
    """Tek Locust sürecindeki ortak durum: hazır sayısı, ölçüm penceresi, kayıtlar."""

    hedef: int = 0
    hazir: int = 0
    basarisiz: int = 0
    biten: int = 0
    olcum_baslangic: float | None = None
    olcum_bitis: float | None = None
    basla: Event = field(default_factory=Event)
    istekler: list[tuple] = field(default_factory=list)
    adaylar: list[dict] = field(default_factory=list)
    videolar: list[kaynak.VideoKaynagi] = field(default_factory=list)
    dogrulama_kareleri: list[list[bytes]] = field(default_factory=list)


DURUM = KosuDurumu()
_SIRA = itertools.count(1)
_ORTAM = None  # Locust ortamı; init olayında atanıyor
GUNLUK = logging.getLogger("deney3")


@events.init_command_line_parser.add_listener
def _secenekler(parser) -> None:
    ayristirici = parser  # Locust bağımsız değişkeni bu adla veriyor
    ayristirici.add_argument("--sinav-id", default="", help="Koşunun sınavı (hazirla.py sinav)")
    ayristirici.add_argument("--kare-hizi", type=int, default=1, help="Saniyede kare: 1 ya da 2")
    ayristirici.add_argument("--videolar", default="", help="Ekip videolarının klasörü (D3 videolarından ayrı)")
    ayristirici.add_argument("--olcum-sn", type=int, default=deney.OLCUM_SN)
    ayristirici.add_argument("--hazirlik-sn", type=int, default=240, help="Adayların hazır olması için en uzun bekleme")
    ayristirici.add_argument("--ses-bicimi", default="webm", choices=["webm", "wav"])
    ayristirici.add_argument("--cikti", default="sonuclar/deneme")


@events.init.add_listener
def _videolari_yukle(environment, **_) -> None:
    """Videolar koşu başlamadan belleğe alınıyor: çözme işi ölçüm sırasında Locust makinesini yormasın."""
    global _ORTAM
    _ORTAM = environment
    secenek = environment.parsed_options
    if secenek is None or not secenek.sinav_id:
        return  # yalnızca --help ya da arayüz; koşu değil
    if not secenek.videolar:
        raise SystemExit("--videolar gerekli (ekip videolarının klasörü).")
    yollar = kaynak.videolari_bul(Path(secenek.videolar))
    sure = zamanlama.gerekli_sure_sn(secenek.num_users or 1, len(yollar), secenek.olcum_sn)
    for yol in yollar:
        DURUM.videolar.append(kaynak.videoyu_yukle(yol, secenek.kare_hizi, sure, secenek.ses_bicimi))
        # Doğrulama, kayıt fotoğrafı gibi videonun başından (aday kameraya bakarak başlıyor).
        bas = kaynak.video_kareleri(yol, 2, sure_sn=DOGRULAMA_KARESI * DOGRULAMA_DENEME / 2 + 1)
        DURUM.dogrulama_kareleri.append(bas)
    DURUM.hedef = secenek.num_users or 0


def _olcumu_baslat_gerekirse(zorla: bool = False) -> None:
    if DURUM.basla.is_set():
        return
    if zorla or DURUM.hazir + DURUM.basarisiz >= DURUM.hedef:
        secenek_sn = _secenek().olcum_sn
        DURUM.olcum_baslangic = time.time() + 1.0  # herkes aynı tikten başlasın diye küçük pay
        DURUM.olcum_bitis = DURUM.olcum_baslangic + secenek_sn
        DURUM.basla.set()


def _bitir_gerekirse() -> None:
    """Bütün adaylar teslim ettiyse ya da kurulumda düştüyse koşu kapanır; süre sınırını beklemez."""
    if DURUM.biten + DURUM.basarisiz >= DURUM.hedef:
        gevent.spawn_later(2.0, _ORTAM.runner.quit)


def _secenek():
    return _ORTAM.parsed_options


class SanalAday(HttpUser):
    def on_start(self) -> None:
        self.sira = next(_SIRA)
        self.eposta = deney.aday_epostasi(self.sira)
        self.video_no = deney.video_indeksi(self.sira, len(DURUM.videolar))
        self.kayit = {"sira": self.sira, "eposta": self.eposta, "video": DURUM.videolar[self.video_no].ad}
        DURUM.adaylar.append(self.kayit)
        self.istemci = Istemci(self.client)
        self.oturum_id = None
        try:
            self.oturum_id = self._sinava_gir()
        except (requests.RequestException, ApiHatasi, RuntimeError) as hata:
            # Kurulum hatası koşuyu durdurmasın: kaydediliyor, aday görevde sessizce duruyor (adaylar.csv'de görünür).
            self.kayit["hata"] = str(hata)[:500]
            GUNLUK.warning("%s kuruluma giremedi: %s", self.eposta, str(hata)[:200])
            DURUM.basarisiz += 1
            _olcumu_baslat_gerekirse()
            _bitir_gerekirse()
            return
        self.kayit["oturum_id"] = self.oturum_id
        DURUM.hazir += 1
        _olcumu_baslat_gerekirse()

    def _sinava_gir(self) -> str:
        secenek = _secenek()
        self.istemci.giris(self.eposta, deney.sifre())
        oturum = self.istemci.oturum_baslat(secenek.sinav_id)
        if oturum.durum != "ConsentPending":
            raise RuntimeError(f"Oturum {oturum.durum} durumunda; her koşu yeni sınavla başlamalı.")
        self.istemci.oturum_rizasi(oturum.id)
        self.istemci.ajansiz_devam(oturum.id)

        kareler = DURUM.dogrulama_kareleri[self.video_no]
        for deneme in range(DOGRULAMA_DENEME):
            secilen = kareler[deneme * DOGRULAMA_KARESI : (deneme + 1) * DOGRULAMA_KARESI] or kareler[:DOGRULAMA_KARESI]
            yanit = self.istemci.dogrula(oturum.id, secilen)
            if yanit.status_code == 200:
                return oturum.id
            gevent.sleep(1.0)
        raise ApiHatasi("dogrula", yanit.status_code, yanit.text)

    def _ikinci_istemci(self) -> Istemci:
        # Ses ve yoklama kareden bağımsız gidiyor (tarayıcıdaki gibi); ayrı bağlantı havuzu, aynı belirteç.
        http = HttpSession(base_url=self.host, request_event=self.environment.events.request, user=self)
        ikinci = Istemci(http)
        ikinci.belirtec = self.istemci.belirtec
        return ikinci

    def _kaydet(self, tur: str, gonderim: float, yanit_ani: float, durum: int, sure_ms: float) -> None:
        DURUM.istekler.append((self.sira, self.oturum_id, tur, gonderim, yanit_ani, durum, round(sure_ms, 2)))

    def _gonder(self, tur: str, islem) -> None:
        gonderim = time.time()
        bas = time.perf_counter()
        try:
            durum = islem().status_code
        except requests.RequestException:  # zaman aşımı ya da bağlantı hatası: kare işlenemedi
            durum = 0
        self._kaydet(tur, gonderim, time.time(), durum, (time.perf_counter() - bas) * 1000)

    def _ses_dongusu(self, istemci: Istemci, baslangic: float, bitis: float) -> None:
        sesler = DURUM.videolar[self.video_no].sesler
        if not sesler:
            return
        ilk = zamanlama.baslangic_karesi(self.sira, len(DURUM.videolar), 1)
        k = 0
        while (an := baslangic + k * SES_ARALIGI_SN) < bitis:
            gevent.sleep(max(0.0, an - time.time()))
            parca = sesler[(ilk + k) % len(sesler)]
            # Tarayıcı önceki parçanın yanıtını beklemiyor (K-52): her parça kendi greenlet'inde.
            gevent.spawn(self._gonder, "ses", lambda p=parca: istemci.ses_gonder(self.oturum_id, p))
            k += 1

    def _yoklama_dongusu(self, istemci: Istemci, bitis: float) -> None:
        while time.time() < bitis:
            gevent.sleep(YOKLAMA_SN)
            # Hata Locust istatistiğine zaten yazılıyor; yoklama sürsün.
            with contextlib.suppress(requests.RequestException, ApiHatasi):
                istemci.oturum(self.oturum_id)

    @task
    def sinav(self) -> None:
        if self.oturum_id is None:
            raise StopUser()  # kurulumda düştü; on_start'ta kaydedildi
        secenek = _secenek()
        if not DURUM.basla.wait(timeout=secenek.hazirlik_sn):
            _olcumu_baslat_gerekirse(zorla=True)
        aralik = 1.0 / secenek.kare_hizi
        # Tarayıcılardaki zamanlayıcıların evresi farklı; hepsi aynı milisaniyede göndermesin.
        baslangic = DURUM.olcum_baslangic + random.uniform(0, aralik)
        bitis = DURUM.olcum_bitis
        ikinci = self._ikinci_istemci()
        yan_isler = [
            gevent.spawn(self._ses_dongusu, ikinci, baslangic, bitis),
            gevent.spawn(self._yoklama_dongusu, ikinci, bitis),
        ]

        kareler = DURUM.videolar[self.video_no].kareler
        ilk = zamanlama.baslangic_karesi(self.sira, len(DURUM.videolar), secenek.kare_hizi)
        k = gonderilen = 0
        while (an := baslangic + k * aralik) < bitis:
            gevent.sleep(max(0.0, an - time.time()))
            kare = kareler[(ilk + k) % len(kareler)]
            self._gonder("kare", lambda kare=kare: self.istemci.kare_gonder(self.oturum_id, kare))
            gonderilen += 1
            k = max(k + 1, zamanlama.sonraki_tik(baslangic, aralik, time.time()))

        gevent.joinall(yan_isler, timeout=YOKLAMA_SN + 1)
        self.kayit["tik"] = zamanlama.tik_sayisi(baslangic, aralik, bitis)
        self.kayit["gonderilen_kare"] = gonderilen
        try:
            self.istemci.teslim(self.oturum_id)
        except (requests.RequestException, ApiHatasi) as hata:
            self.kayit["teslim_hatasi"] = str(hata)[:300]
        DURUM.biten += 1
        _bitir_gerekirse()
        raise StopUser()


@events.quitting.add_listener
def _sonuclari_yaz(environment, **_) -> None:
    secenek = environment.parsed_options
    if secenek is None or not secenek.sinav_id:
        return
    cikti = Path(secenek.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    with open(cikti / "istekler.csv", "w", newline="", encoding="utf-8") as dosya:
        yazici = csv.writer(dosya)
        yazici.writerow(["aday", "oturum_id", "tur", "gonderim", "yanit", "durum", "sure_ms"])
        yazici.writerows(DURUM.istekler)
    with open(cikti / "adaylar.csv", "w", newline="", encoding="utf-8") as dosya:
        alanlar = ["sira", "eposta", "video", "oturum_id", "tik", "gonderilen_kare", "hata", "teslim_hatasi"]
        yazici = csv.DictWriter(dosya, fieldnames=alanlar)
        yazici.writeheader()
        yazici.writerows(sorted(DURUM.adaylar, key=lambda a: a["sira"]))
    ozet = {
        "sinav_id": secenek.sinav_id,
        "aday": DURUM.hedef,
        "hazir": DURUM.hazir,
        "basarisiz": DURUM.basarisiz,
        "kare_hizi": secenek.kare_hizi,
        "ses_bicimi": secenek.ses_bicimi,
        "olcum_baslangic": DURUM.olcum_baslangic,
        "olcum_bitis": DURUM.olcum_bitis,
        "host": environment.host,
        "video_sayisi": len(DURUM.videolar),
    }
    (cikti / "olcum.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
