"""CelebA-Spoof test alt kümesinin etiketleri ve kartın saldırı türleriyle eşleştirmesi (D6).

Kaynak: github.com/ZhangYuanhan-AI/CelebA-Spoof (yalnızca ticari olmayan araştırma; veri seti ve ondan türetilen
veri dağıtılmaz, repoya girmez). Etiket dosyası: <root>/metas/intra_test/test_label.json; anahtar görüntünün
<root>'a göre yolu, değer 44 elemanlı liste:
    [0:40] yüz öznitelikleri, [40] saldırı türü, [41] ışık, [42] ortam, [43] canlı (0) / sahte (1)
Dizin anlamları resmî README'den ve intra_dataset_code/client.py'den ("43 is the index of Live/Spoof label").

Kodların sayısal karşılığı: README tabloları "Live, Normal, Strong, Back, Dark" ve "Live, Indoor, Outdoor" sırasıyla
veriyor; 0'dan başlayan sıra varsayıldı.
- Işık: gerçek test kümesinde dağılım makaledeki oranlarla tutarlı; canlı görüntülerde ışık etiketi yok (kod 0).
- Açık kalanlar (docs/deney1/README.md, "Doğrulanacaklar"): ortam kodlarının karşılığı ve "PC" (7) türünün dizüstü
  ekranı olduğu (README yalnızca "PC" diyor; masaüstü monitörü de kapsıyor olabilir).
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

LABEL_FILE = PurePosixPath("metas/intra_test/test_label.json")
LABEL_LENGTH = 44
SPOOF_TYPE_INDEX, ILLUMINATION_INDEX, ENVIRONMENT_INDEX, LIVE_SPOOF_INDEX = 40, 41, 42, 43

SPOOF_TYPES = {
    0: "Live", 1: "Photo", 2: "Poster", 3: "A4", 4: "Face Mask", 5: "Upper Body Mask", 6: "Region Mask",
    7: "PC", 8: "Pad", 9: "Phone", 10: "3D Mask",
}
LIVE_TYPE = 0
# Kod 0 = "Live": ışık/ortam etiketi yok (canlı görüntüler). Işık kodları doğrulandı, ortam kodları açık (modül açıklaması).
ILLUMINATIONS = {0: "Live", 1: "Normal", 2: "Strong", 3: "Back", 4: "Dark"}
ENVIRONMENTS = {0: "Live", 1: "Indoor", 2: "Outdoor"}
NO_LABEL = 0
# H1'in "normal" ve "düşük" ışığı (Öneri Formu 1.1) CelebA-Spoof'ta Normal ve Dark.
NORMAL_LIGHT, LOW_LIGHT = 1, 4

# Kartın üç saldırı grubu (APCER_max bunlar üzerinden). Pad ve maskeler kartta yok: kendi satırlarında raporlanır.
CARD_GROUPS = {
    "basili": (1, 2, 3),   # Photo, Poster, A4
    "telefon": (9,),       # Phone
    "dizustu": (7,),       # PC (dizüstü olduğu doğrulanmadı; açık madde)
}
GROUP_NAMES = {
    "basili": "Basılı fotoğraf (Photo, Poster, A4)",
    "telefon": "Telefon ekranı (Phone)",
    "dizustu": "Dizüstü ekranı (PC)",
}
SHORT_GROUP_NAMES = {"basili": "Basılı fotoğraf", "telefon": "Telefon ekranı", "dizustu": "Dizüstü ekranı"}
GROUP_OF_TYPE = {t: group for group, types in CARD_GROUPS.items() for t in types}


@dataclass(frozen=True)
class Sample:
    path: str            # <root>'a göre, "/" ayraçlı
    live: bool
    spoof_type: int
    illumination: int
    environment: int

    @property
    def group(self) -> str | None:
        """Kartın grubu ("basili", "telefon", "dizustu"); canlıda ve kart dışı türlerde None."""
        return GROUP_OF_TYPE.get(self.spoof_type)


class LabelError(ValueError):
    pass


def _code(values: list, index: int, allowed: dict[int, str], key: str) -> int:
    value = values[index]
    if isinstance(value, bool) or not isinstance(value, int) or value not in allowed:
        raise LabelError(f"{key}: {index}. değer beklenmiyor: {value!r}")
    return value


def safe_relative(key: str) -> str:
    """Etiket anahtarı <root>'un içinde kalan göreli bir yol olmalı (mutlak yol ve '..' reddedilir)."""
    path = PurePosixPath(key.replace("\\", "/"))
    if not key or path.is_absolute() or ":" in path.parts[0] or ".." in path.parts:
        raise LabelError(f"Etiket anahtarı göreli bir yol değil: {key!r}")
    return str(path)


def parse_labels(data: object) -> list[Sample]:
    """test_label.json içeriği → yola göre sıralı örnekler. Tutarsız etiket LabelError."""
    if not isinstance(data, dict) or not data:
        raise LabelError("Etiket dosyası boş ya da sözlük değil")
    samples = []
    for key, values in data.items():
        if not isinstance(values, list) or len(values) != LABEL_LENGTH:
            raise LabelError(f"{key}: {LABEL_LENGTH} elemanlı liste bekleniyor")
        spoof_type = _code(values, SPOOF_TYPE_INDEX, SPOOF_TYPES, key)
        live_flag = _code(values, LIVE_SPOOF_INDEX, {0: "live", 1: "spoof"}, key)
        live = live_flag == 0
        if live != (spoof_type == LIVE_TYPE):
            raise LabelError(f"{key}: canlı/sahte etiketi ({live_flag}) saldırı türüyle ({spoof_type}) çelişiyor")
        samples.append(Sample(
            path=safe_relative(key), live=live, spoof_type=spoof_type,
            illumination=_code(values, ILLUMINATION_INDEX, ILLUMINATIONS, key),
            environment=_code(values, ENVIRONMENT_INDEX, ENVIRONMENTS, key),
        ))
    samples.sort(key=lambda s: s.path)
    return samples


def read_labels(path: Path) -> list[Sample]:
    with open(path, encoding="utf-8") as f:
        return parse_labels(json.load(f))


def resolve(root: Path, sample: Sample) -> Path:
    return root.joinpath(*PurePosixPath(sample.path).parts)


def label_summary(samples: list[Sample]) -> str:
    """Tür × ışık ve tür × ortam sayıları; kod anlamlarını veri indirildiğinde doğrulamak için."""
    total = (f"Toplam {len(samples)} görüntü: canlı {sum(s.live for s in samples)}, "
             f"sahte {sum(not s.live for s in samples)}")
    lines = [total, "", "Tür × ışık kodu (0 = etiket yok):"]
    by_light = Counter((s.spoof_type, s.illumination) for s in samples)
    by_env = Counter((s.spoof_type, s.environment) for s in samples)
    for t in sorted({s.spoof_type for s in samples}):
        lights = ", ".join(f"{ILLUMINATIONS[i]}={by_light[(t, i)]}" for i in ILLUMINATIONS if by_light[(t, i)])
        lines.append(f"  {t:>2} {SPOOF_TYPES[t]:<16} {lights}")
    lines += ["", "Tür × ortam kodu (0 = etiket yok):"]
    for t in sorted({s.spoof_type for s in samples}):
        envs = ", ".join(f"{ENVIRONMENTS[e]}={by_env[(t, e)]}" for e in ENVIRONMENTS if by_env[(t, e)])
        lines.append(f"  {t:>2} {SPOOF_TYPES[t]:<16} {envs}")
    return "\n".join(lines)
