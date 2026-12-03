"""AI-Guard API'si için küçük istemci (A6, Deney 3).

Sanal aday, sınava tarayıcıdaki adaylarla aynı uçlardan giriyor: giriş → oturum → oturum rızası → ajansız devam →
yüz doğrulama → kare ve ses. Hazırlık betiği (hazirla.py) `requests.Session`, Locust ise kendi `HttpSession`'ını
veriyor; ikisi de `requests` arayüzünde olduğu için aynı sınıf kullanılıyor.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import requests

# Kurulum adımlarının zaman aşımı; doğrulama vision'da canlılık + eşleştirme yaptığı için uzun.
KURULUM_ZAMAN_ASIMI = 30
# Sınav sırası istekleri. API'nin vision çağrısı 3 sn'de kesiliyor (K-45); bunun üstünde bir pay.
IZLEME_ZAMAN_ASIMI = 10

AJANSIZ_GEREKCE = "Deney 3 (A6) sanal adayı: yük testi, ajan kurulmadı."


class ApiHatasi(Exception):
    def __init__(self, adim: str, durum: int, govde: str) -> None:
        super().__init__(f"{adim}: HTTP {durum} {govde[:300]}")
        self.adim = adim
        self.durum = durum


@dataclass(frozen=True)
class Oturum:
    id: str
    durum: str


class Istemci:
    """`http`: requests.Session ya da Locust HttpSession. `taban`: Locust'ta boş (host Locust'tan), aksi hâlde API adresi."""

    def __init__(self, http: requests.Session, taban: str = "") -> None:
        self.http = http
        self.taban = taban.rstrip("/")
        self.belirtec: str | None = None
        # Locust'un HttpSession'ı istatistik için "name" alıyor; düz requests almıyor.
        self._locust = hasattr(http, "request_event")

    def istek(
        self,
        yontem: str,
        yol: str,
        adim: str,
        beklenen: tuple[int, ...] = (200,),
        zaman_asimi: float = KURULUM_ZAMAN_ASIMI,
        **kw: Any,
    ) -> requests.Response:
        basliklar = dict(kw.pop("headers", {}) or {})
        if self.belirtec:
            basliklar["Authorization"] = f"Bearer {self.belirtec}"
        if self._locust:
            kw["name"] = adim
        yanit = self.http.request(yontem, self.taban + yol, headers=basliklar, timeout=zaman_asimi, **kw)
        if beklenen and yanit.status_code not in beklenen:
            raise ApiHatasi(adim, yanit.status_code, yanit.text)
        return yanit

    # ----- Giriş -----

    def giris(self, eposta: str, sifre: str) -> None:
        yanit = self.istek("POST", "/api/auth/login", "giris", json={"email": eposta, "password": sifre})
        self.belirtec = yanit.json()["accessToken"]

    # ----- Hazırlık (yönetici ve aday, bir kez) -----

    def riza_metni_surumu(self, tur: str) -> str:
        """Güncel rıza metninin sürümü: `Biometric` ya da `Session` (K-32)."""
        return self.istek("GET", f"/api/consent-texts/{tur}", "riza-metni").json()["version"]

    def biyometrik_durum(self) -> dict[str, Any]:
        return self.istek("GET", "/api/me/biometric", "biyometrik-durum").json()

    def biyometrik_riza_ver(self) -> None:
        surum = self.riza_metni_surumu("Biometric")
        self.istek("POST", "/api/me/biometric-consent", "biyometrik-riza", (204,), json={"textVersion": surum})

    def adaylar(self) -> list[dict[str, Any]]:
        return self.istek("GET", "/api/users", "kullanicilar", params={"role": "Candidate"}).json()

    def kayit_fotografi_yukle(self, aday_id: str, jpeg: bytes) -> None:
        """Yönetici yüklüyor (K-27, deneme turu kararı); aday rıza vermiş olmalı."""
        self.istek(
            "POST",
            f"/api/users/{aday_id}/photo",
            "kayit-fotografi",
            (200, 201, 204),
            files={"photo": ("kayit.jpg", jpeg, "image/jpeg")},
        )

    def sinav_olustur(self, ad: str, sure_dk: int, saklama_gun: int = 1) -> str:
        simdi = datetime.now(UTC)
        govde = {
            "name": ad,
            "type": "GeneralAptitude",
            "durationMinutes": sure_dk,
            # Pencere hemen açık; koşu birkaç dakika sürüyor.
            "windowStartAt": (simdi - timedelta(minutes=5)).isoformat(),
            "windowEndAt": (simdi + timedelta(days=1)).isoformat(),
            # Deney verisi (olaylar, kanıt kareleri) analizden sonra saklama göreviyle silinsin.
            "retentionDays": saklama_gun,
        }
        return self.istek("POST", "/api/exams", "sinav-olustur", (201,), json=govde).json()["id"]

    def soru_ekle(self, sinav_id: str, sira: int) -> None:
        govde = {
            "text": f"Deney sorusu {sira}",
            "options": ["A", "B", "C", "D"],
            "correctOptionIndex": 0,
            "order": sira,
        }
        self.istek("POST", f"/api/exams/{sinav_id}/questions", "soru-ekle", (200, 201), json=govde)

    def aday_ata(self, sinav_id: str, aday_id: str) -> None:
        govde = {"userId": aday_id, "role": "Candidate"}
        self.istek("POST", f"/api/exams/{sinav_id}/assignments", "aday-ata", (201,), json=govde)

    # ----- Sanal adayın sınava girişi -----

    def oturum_baslat(self, sinav_id: str) -> Oturum:
        veri = self.istek("POST", f"/api/exams/{sinav_id}/sessions", "oturum-baslat", (200, 201)).json()
        return Oturum(veri["sessionId"], veri["state"])

    def oturum_rizasi(self, oturum_id: str) -> None:
        surum = self.riza_metni_surumu("Session")
        govde = {"accepted": True, "textVersion": surum}
        self.istek("POST", f"/api/sessions/{oturum_id}/consent", "oturum-rizasi", json=govde)

    def ajansiz_devam(self, oturum_id: str) -> None:
        govde = {"mode": "noAgent", "reason": AJANSIZ_GEREKCE}
        self.istek("POST", f"/api/sessions/{oturum_id}/agent/continue", "ajansiz-devam", json=govde)

    def dogrula(self, oturum_id: str, kareler: list[bytes]) -> requests.Response:
        """Sınav başı yüz doğrulama (3–5 kare). 422 (canlılık/eşleşme) çağırana bırakılıyor; yeniden denenebilir."""
        dosyalar = [("frames", (f"kare{i}.jpg", kare, "image/jpeg")) for i, kare in enumerate(kareler)]
        return self.istek("POST", f"/api/sessions/{oturum_id}/verify", "dogrula", (200, 422), files=dosyalar)

    def oturum(self, oturum_id: str) -> dict[str, Any]:
        return self.istek("GET", f"/api/sessions/{oturum_id}", "oturum-yoklama", zaman_asimi=IZLEME_ZAMAN_ASIMI).json()

    def kare_gonder(self, oturum_id: str, jpeg: bytes) -> requests.Response:
        """Durum kodu çağıranda değerlendiriliyor (202 dışındakiler işlenemeyen kare sayılıyor)."""
        return self.istek(
            "POST",
            f"/api/sessions/{oturum_id}/frames",
            "/frames",
            (),
            zaman_asimi=IZLEME_ZAMAN_ASIMI,
            files={"frame": ("kare.jpg", jpeg, "image/jpeg")},
        )

    def ses_gonder(self, oturum_id: str, parca: bytes) -> requests.Response:
        tur, ad = ("audio/wav", "parca.wav") if parca[:4] == b"RIFF" else ("audio/webm", "parca.webm")
        return self.istek(
            "POST",
            f"/api/sessions/{oturum_id}/audio",
            "/audio",
            (),
            zaman_asimi=IZLEME_ZAMAN_ASIMI,
            files={"audio": (ad, parca, tur)},
        )

    def teslim(self, oturum_id: str) -> None:
        self.istek("POST", f"/api/sessions/{oturum_id}/submit", "teslim", (200, 204, 409))
