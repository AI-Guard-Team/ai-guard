"""CelebA-Spoof'un bölünmüş zip arşivinden (CelebA_Spoof.zip.001 … .074) yalnızca test kısmını almak (D6).

    cd vision
    .venv\\Scripts\\python -m deney1.celeba_zip plan --last C:\\datasets\\celeba-zip\\CelebA_Spoof.zip.074 --parts 74
    .venv\\Scripts\\python -m deney1.celeba_zip extract --parts-dir C:\\datasets\\celeba-zip ^
        --last C:\\datasets\\celeba-zip\\CelebA_Spoof.zip.074 --out C:\\datasets\\celeba-spoof
    .venv\\Scripts\\python -m deney1.score_images --root C:\\datasets\\celeba-spoof --summary

Arşiv 7-Zip tarzı düz bölünmüş tek bir zip: parçalar art arda eklenince zip dosyasının kendisi oluşur ve zip'teki
bütün konumlar bu birleştirilmiş dosyaya göredir. EOCD (ve ZIP64 EOCD) son parçada, merkezî dizin büyük olasılıkla
da. `plan` yalnızca son parçayı okur (merkezî dizin sığmıyorsa gereken önceki parçaları adıyla ister), parça
boyutunu hesaplar ve istenen öneklerdeki (<kök>/Data/test/, <kök>/metas/intra_test/) girdilerin hangi parçalarda
olduğunu yazar. Kök klasörün adı arşivden okunur.

Bir girdinin kapladığı aralık, yerel başlığının başından bir sonraki girdinin yerel başlığına (son girdide merkezî
dizine) kadardır: yerel başlıktaki ek alanın uzunluğu ve veri tanımlayıcısı (data descriptor) merkezî dizinden
bilinmez, bu sınır ikisini de kapsar.

`extract` yalnızca eldeki parçalarla, 7-Zip olmadan çıkarır (stored ve deflate). Kök klasör atılır: çıktı
score_images'ın beklediği yapıda (<out>/Data/test/…, <out>/metas/intra_test/test_label.json). Gereken bir parça
eksikse ya da boyutu yanlışsa hiçbir şey yazılmadan durur; --available-only ile durmaz, yalnızca bayt aralığı
tamamen eldeki parçalarda kalan girdileri çıkarır (parça sınırına taşan girdi, öbür parça yoksa atlanır) ve
çıkarılan/atlanan görüntü sayısını ve kullanılan parçaları yazar. Her dosyanın CRC32'si doğrulanır; dosya önce
geçici adla yazılır, ancak doğrulanınca asıl adına taşınır. Yarıda kalırsa aynı komut yeniden çalıştırılır,
tamamlanmış dosyalar atlanır.

Arşiv güvenilmeyen veri. İstenen öneklerdeki adlar sıkı kurallarla denetlenir (unsafe_reason); biri güvensizse
çıkarma başlamaz. Arşivin geri kalanındaki güvensiz adlar yalnızca uyarı olarak sayılır, onlar diske yazılmaz.
Yalnızca --out altına, yalnızca düz dosya yazılır (sembolik bağ oluşturulmaz); --out repo içinde olamaz. Dosya
adlarından hiçbir şey çalıştırılmaz. Yalnızca standart kütüphane.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import stat
import struct
import sys
import zlib
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path

from deney1.celeba_spoof import LABEL_FILE

# score_images'ın beklediği yapı: <root>/Data/test/… ve <root>/metas/intra_test/test_label.json (celeba_spoof.py).
PREFIXES = ("Data/test/", "metas/intra_test/")

LOCAL_SIG, CENTRAL_SIG = 0x04034B50, 0x02014B50
EOCD_SIG, ZIP64_EOCD_SIG, ZIP64_LOCATOR_SIG = 0x06054B50, 0x06064B50, 0x07064B50
LOCAL_HEADER = struct.Struct("<IHHHHHIIIHH")             # 30 bayt
CENTRAL_HEADER = struct.Struct("<IHHHHHHIIIHHHHHII")     # 46 bayt
EOCD = struct.Struct("<IHHHHIIH")                        # 22 bayt
ZIP64_LOCATOR = struct.Struct("<IIQI")                   # 20 bayt
ZIP64_EOCD = struct.Struct("<IQHHIIQQQQ")                # 56 bayt (genişletilebilir veri alanı olmadan)
ZIP64_EXTRA_ID = 0x0001
U16, U32 = 0xFFFF, 0xFFFFFFFF

STORED, DEFLATED = 0, 8
SUPPORTED_METHODS = {STORED: "stored", DEFLATED: "deflate"}
METHOD_NAMES = {1: "shrink", 6: "implode", 9: "deflate64", 12: "bzip2", 14: "lzma", 93: "zstd", 95: "xz",
                98: "ppmd", 99: "AES şifreleme"}
FLAG_ENCRYPTED, FLAG_UTF8 = 0x0001, 0x0800
HOST_UNIX = 3

WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                    *(f"LPT{i}" for i in range(1, 10))}
WINDOWS_INVALID = set('<>"|?*')
EXAMPLES = 5  # uyarılarda gösterilen örnek sayısı
CHUNK = 1 << 20
TMP_SUFFIX = ".celeba_zip.tmp"  # CRC doğrulanana kadar; asıl ad yalnızca tamamlanmış dosyada


class ZipPlanError(Exception):
    """Kullanıcıya olduğu gibi gösterilen hata."""


# ---------- parçalar ----------

@dataclass(frozen=True)
class Layout:
    """Parçaların adı ve boyutu. Parça numaraları 1'den başlar; son parça hariç hepsi part_size bayt."""
    stem: str          # "CelebA_Spoof.zip"
    width: int         # numaranın hane sayısı ("074" → 3)
    count: int
    part_size: int
    last_size: int

    def name(self, i: int) -> str:
        return f"{self.stem}.{i:0{self.width}d}"

    def size(self, i: int) -> int:
        return self.last_size if i == self.count else self.part_size

    def start(self, i: int) -> int:
        return (i - 1) * self.part_size

    @property
    def total(self) -> int:
        return self.start(self.count) + self.last_size

    def part_of(self, offset: int) -> int:
        return min(offset // self.part_size + 1, self.count)

    def parts_for(self, start: int, end: int) -> range:
        """[start, end) aralığının değdiği parçalar."""
        return range(self.part_of(start), self.part_of(max(start, end - 1)) + 1)


def split_name(path: Path) -> tuple[str, int, int]:
    """"CelebA_Spoof.zip.074" → ("CelebA_Spoof.zip", 74, 3)."""
    m = re.fullmatch(r"(?P<stem>.+)\.(?P<num>\d+)", path.name)
    if not m:
        raise ZipPlanError(f"Son parçanın adı .001 / .002 … biçiminde değil: {path.name}")
    return m["stem"], int(m["num"]), len(m["num"])


class SplitReader:
    """Parçaları art arda eklenmiş tek bir dosya gibi okur. Son parça --last'tan, diğerleri parts_dir'den."""

    def __init__(self, layout: Layout, parts_dir: Path, last: Path):
        self.layout = layout
        self.parts_dir = parts_dir
        self.last = last
        self._files: dict[int, object] = {}
        self._stack = ExitStack()

    def path(self, i: int) -> Path:
        return self.last if i == self.layout.count else self.parts_dir / self.layout.name(i)

    def problem(self, i: int) -> str | None:
        """Parça yoksa ya da boyutu beklenenden farklıysa açıklama (yarım indirilmiş parça dahil)."""
        p = self.path(i)
        if not p.is_file():
            return f"{self.layout.name(i)} eksik"
        size, expected = p.stat().st_size, self.layout.size(i)
        if size != expected:
            return f"{self.layout.name(i)} boyutu {fmt_int(size)} bayt, beklenen {fmt_int(expected)}"
        return None

    def problems(self, parts) -> list[str]:
        return [p for p in (self.problem(i) for i in parts) if p]

    def _open(self, i: int):
        f = self._files.get(i)
        if f is None:
            problem = self.problem(i)
            if problem:
                raise ZipPlanError(f"Parça kullanılamıyor: {problem}")
            f = self._files[i] = self._stack.enter_context(self.path(i).open("rb"))
        return f

    def read(self, offset: int, n: int) -> bytes:
        if offset < 0 or offset + n > self.layout.total:
            raise ZipPlanError(f"Arşivin dışında okuma: {offset}+{n} (arşiv {self.layout.total} bayt)")
        chunks = []
        while n > 0:
            i = self.layout.part_of(offset)
            local = offset - self.layout.start(i)
            f = self._open(i)
            f.seek(local)
            chunk = f.read(min(n, self.layout.size(i) - local))
            if not chunk:
                raise ZipPlanError(f"{self.layout.name(i)} beklenenden kısa")
            chunks.append(chunk)
            offset += len(chunk)
            n -= len(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        self._stack.close()
        self._files.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---------- EOCD ve parça boyutu ----------

@dataclass(frozen=True)
class EndRecord:
    entries: int
    cd_offset: int     # birleştirilmiş arşivde
    cd_size: int
    zip64: bool
    last_start: int    # son parçanın birleştirilmiş arşivdeki başlangıcı


def read_end_record(last: Path) -> EndRecord:
    """Son parçanın sonundan EOCD'yi (ve varsa ZIP64 locator ile ZIP64 EOCD'yi) okur.

    Son parçanın arşivdeki başlangıcı, sonu bilinen bir kaydın iki konumunun farkı: ZIP64'te kaydın mutlak konumu
    locator'da yazıyor, değilse EOCD merkezî dizinin hemen arkasında.
    """
    size = last.stat().st_size
    with open(last, "rb") as f:
        tail_len = min(size, EOCD.size + U16)
        f.seek(size - tail_len)
        tail = f.read(tail_len)
        tail_start = size - tail_len

        pos = len(tail)
        while True:
            pos = tail.rfind(struct.pack("<I", EOCD_SIG), 0, pos)
            if pos < 0:
                raise ZipPlanError(f"EOCD bulunamadı: {last.name} bir zip arşivinin son parçası değil ya da yarım "
                                   "indirilmiş")
            if pos + EOCD.size <= len(tail):
                fields = EOCD.unpack_from(tail, pos)
                if pos + EOCD.size + fields[7] == len(tail):  # yorum alanı dosyanın sonuna kadar
                    break
        _, disk, cd_disk, entries_disk, entries, cd_size, cd_offset, _ = fields
        eocd_local = tail_start + pos

        def read_at(offset: int, n: int) -> bytes:
            f.seek(offset)
            return f.read(n)

        locator_local = eocd_local - ZIP64_LOCATOR.size
        locator = read_at(locator_local, ZIP64_LOCATOR.size) if locator_local >= 0 else b""
        if len(locator) == ZIP64_LOCATOR.size and struct.unpack_from("<I", locator)[0] == ZIP64_LOCATOR_SIG:
            _, z_disk, z_offset, total_disks = ZIP64_LOCATOR.unpack(locator)
            record_local = locator_local - ZIP64_EOCD.size
            record = read_at(record_local, ZIP64_EOCD.size) if record_local >= 0 else b""
            if len(record) != ZIP64_EOCD.size or struct.unpack_from("<I", record)[0] != ZIP64_EOCD_SIG:
                raise ZipPlanError("ZIP64 EOCD kaydı locator'ın hemen önünde değil (son parçanın başında ya da "
                                   "genişletilebilir veri alanlı); desteklenmiyor")
            (_, record_size, _, _, disk, cd_disk, entries_disk, entries, cd_size,
             cd_offset) = ZIP64_EOCD.unpack(record)
            if record_size != ZIP64_EOCD.size - 12:
                raise ZipPlanError(f"ZIP64 EOCD kaydının boyutu beklenmiyor: {record_size}")
            if z_disk != 0 or total_disks != 1:
                raise ZipPlanError("Arşiv çok diskli (spanned) bir zip; yalnızca düz bölünmüş (.001, .002 …) "
                                   "arşiv destekleniyor")
            if cd_offset + cd_size != z_offset:
                raise ZipPlanError("Merkezî dizin ZIP64 EOCD kaydının hemen önünde bitmiyor; arşiv beklenen "
                                   "biçimde değil")
            end_abs, end_local, zip64 = z_offset, record_local, True
        else:
            if U32 in (cd_size, cd_offset) or U16 in (entries, entries_disk):
                raise ZipPlanError("EOCD'de ZIP64 değerleri var ama ZIP64 locator bulunamadı")
            end_abs, end_local, zip64 = cd_offset + cd_size, eocd_local, False

    if disk != 0 or cd_disk != 0 or entries_disk != entries:
        raise ZipPlanError("Arşiv çok diskli (spanned) bir zip; yalnızca düz bölünmüş (.001, .002 …) arşiv "
                           "destekleniyor")
    last_start = end_abs - end_local
    if last_start < 0:
        raise ZipPlanError("EOCD'deki konumlar son parçayla tutarsız")
    return EndRecord(entries, cd_offset, cd_size, zip64, last_start)


def compute_layout(last: Path, end: EndRecord, parts: int | None = None, part_size: int | None = None) -> Layout:
    """Parça boyutu = son parçanın başlangıcı / (parça sayısı − 1); tam bölünmeli, son parça ondan büyük olamaz."""
    stem, number, width = split_name(last)
    if parts is not None and parts != number:
        raise ZipPlanError(f"--parts {parts} ama son parçanın numarası {number} ({last.name})")
    count = number
    last_size = last.stat().st_size
    if count == 1:
        if end.last_start != 0:
            raise ZipPlanError(f"Tek parça verildi ama arşiv {fmt_int(end.last_start)} bayt daha önce başlıyor")
        computed = last_size
    else:
        if end.last_start % (count - 1):
            raise ZipPlanError(
                f"Parça boyutu hesaplanamadı: son parçanın başı {fmt_int(end.last_start)} bayt, {count - 1} "
                "eşit parçaya bölünmüyor. Parça sayısı doğru mu, parçalar eşit boyutlu mu?")
        computed = end.last_start // (count - 1)
        if not 0 < last_size <= computed:
            raise ZipPlanError(f"Son parça ({fmt_int(last_size)} bayt) hesaplanan parça boyutundan "
                               f"({fmt_int(computed)} bayt) büyük; parça sayısı yanlış olabilir")
    if part_size is not None and part_size != computed:
        raise ZipPlanError(f"--part-size {fmt_int(part_size)} ama arşivden hesaplanan {fmt_int(computed)} bayt")
    return Layout(stem, width, count, computed, last_size)


# ---------- merkezî dizin ----------

@dataclass
class Entry:
    name: str
    raw_name: bytes
    flags: int
    method: int
    crc: int
    csize: int
    usize: int
    offset: int        # yerel başlığın birleştirilmiş arşivdeki konumu
    made_by: int
    external_attr: int
    end: int = 0       # bir sonraki yerel başlık ya da merkezî dizin

    @property
    def is_dir(self) -> bool:
        return self.name.endswith(("/", "\\"))

    @property
    def is_symlink(self) -> bool:
        mode = self.external_attr >> 16
        return (self.made_by >> 8) == HOST_UNIX and stat.S_ISLNK(mode)

    @property
    def min_end(self) -> int:
        return self.offset + LOCAL_HEADER.size + len(self.raw_name) + self.csize


def _zip64_extra(extra: bytes, usize: int, csize: int, offset: int, disk: int) -> tuple[int, int, int, int]:
    """ZIP64 ek alanı (0x0001): yalnızca 0xFFFFFFFF (disk için 0xFFFF) olan alanlar, bu sırayla."""
    pos = 0
    while pos + 4 <= len(extra):
        header_id, length = struct.unpack_from("<HH", extra, pos)
        body = extra[pos + 4:pos + 4 + length]
        pos += 4 + length
        if header_id != ZIP64_EXTRA_ID:
            continue
        values, p = [], 0
        for value, width in ((usize, 8), (csize, 8), (offset, 8), (disk, 4)):
            if value == (U32 if width == 8 else U16):
                if p + width > len(body):
                    raise ZipPlanError("ZIP64 ek alanı kısa")
                value = int.from_bytes(body[p:p + width], "little")
                p += width
            values.append(value)
        return tuple(values)
    return usize, csize, offset, disk


def parse_central_directory(data: bytes, expected: int) -> list[Entry]:
    entries, pos = [], 0
    while pos < len(data):
        if pos + CENTRAL_HEADER.size > len(data):
            raise ZipPlanError("Merkezî dizin yarım bir kayıtla bitiyor")
        (sig, made_by, _, flags, method, _, _, crc, csize, usize, name_len, extra_len, comment_len, disk, _,
         external_attr, offset) = CENTRAL_HEADER.unpack_from(data, pos)
        if sig != CENTRAL_SIG:
            raise ZipPlanError(f"Merkezî dizinde {len(entries) + 1}. kaydın imzası yanlış")
        pos += CENTRAL_HEADER.size
        raw_name = data[pos:pos + name_len]
        extra = data[pos + name_len:pos + name_len + extra_len]
        pos += name_len + extra_len + comment_len
        usize, csize, offset, disk = _zip64_extra(extra, usize, csize, offset, disk)
        if disk != 0:
            raise ZipPlanError("Arşiv çok diskli (spanned) bir zip; desteklenmiyor")
        name = raw_name.decode("utf-8" if flags & FLAG_UTF8 else "cp437", errors="replace")
        entries.append(Entry(name, raw_name, flags, method, crc, csize, usize, offset, made_by, external_attr))
    if pos != len(data):
        raise ZipPlanError("Merkezî dizin beyan edilen boyutta bitmiyor")
    if len(entries) != expected:
        raise ZipPlanError(f"Merkezî dizinde {len(entries)} girdi var, EOCD {expected} diyor")
    return entries


def set_entry_ends(entries: list[Entry], cd_offset: int) -> None:
    """Her girdinin sonu: bir sonraki yerel başlık (sırayla), son girdide merkezî dizinin başı."""
    ordered = sorted(entries, key=lambda e: e.offset)
    for e, nxt in zip(ordered, ordered[1:] + [None]):
        e.end = cd_offset if nxt is None else nxt.offset


# ---------- ad güvenliği ----------

def unsafe_reason(path: str) -> str | None:
    """Kök klasöre göre yolun --out altında güvenle yazılabilmesi için kurallar; güvenliyse None.

    Ters bölü ayraç sayılır ("..\\" de "..") ve sonra denetlenir. Reddedilenler: boş ad, kontrol karakteri, mutlak
    yol (UNC dahil), sürücü harfi ve ":" (NTFS alternatif veri akışı), "." ve "..", boş bileşen, Windows'ta
    geçersiz karakterler, ayrılmış adlar (CON, NUL, COM1 …) ve nokta ya da boşlukla biten bileşen (Windows sessizce
    kırpar, başka bir adla çakışabilir).
    """
    if not path:
        return "boş ad"
    if any(ord(c) < 32 or ord(c) == 127 for c in path):
        return "kontrol karakteri"
    norm = path.replace("\\", "/")
    if norm.startswith("/"):
        return "mutlak yol"
    components = norm[:-1].split("/") if norm.endswith("/") else norm.split("/")
    for c in components:
        if c == "":
            return "boş bileşen"
        if c in (".", ".."):
            return f"'{c}' bileşeni"
        if ":" in c:
            return "sürücü harfi ya da ':'"
        if WINDOWS_INVALID & set(c):
            return "Windows'ta geçersiz karakter"
        if c[-1] in ". ":
            return "nokta ya da boşlukla biten bileşen"
        if c.split(".")[0].strip().upper() in WINDOWS_RESERVED:
            return f"Windows'a ayrılmış ad ({c})"
    return None


# ---------- plan ----------

@dataclass(frozen=True)
class Selected:
    entry: Entry
    rel: str           # kök klasöre göre, "/" ayraçlı (ör. "Data/test/1/live/a.png")


@dataclass
class Plan:
    layout: Layout
    end: EndRecord
    root: str                                    # "CelebA_Spoof" ya da arşiv kökü için ""
    selected: list[Selected]
    cd_parts: list[int]
    required_parts: list[int]                    # merkezî dizin dahil
    blocking: list[str] = field(default_factory=list)          # extract'ı başlamadan durduranlar
    unsafe_elsewhere: list[tuple[str, str]] = field(default_factory=list)  # (ad, neden), istenen önekler dışı
    corrupt_elsewhere: int = 0

    def prefix(self, p: str) -> str:
        return f"{self.root}/{p}" if self.root else p


def find_root(names: list[str]) -> str:
    """İstenen iki öneki de içeren tek üst klasör (ya da arşiv kökü ""); yoksa ya da birden fazlaysa hata."""
    found: dict[str, set[str]] = {}
    for n in names:
        norm = n.replace("\\", "/")
        for p in PREFIXES:
            if norm.startswith(p):
                found.setdefault("", set()).add(p)
            head, sep, rest = norm.partition("/")
            if sep and rest.startswith(p) and unsafe_reason(head) is None:
                found.setdefault(head, set()).add(p)
    roots = sorted(r for r, ps in found.items() if ps == set(PREFIXES))
    if len(roots) == 1:
        return roots[0]
    seen = "; ".join(f"'{r or '(kök)'}/': {', '.join(sorted(ps))}" for r, ps in sorted(found.items())) or "hiçbiri"
    if not roots:
        raise ZipPlanError(f"Arşivde {' ve '.join(PREFIXES)} birlikte bulunan bir kök klasör yok. Bulunanlar: {seen}")
    raise ZipPlanError(f"Birden fazla aday kök klasör var ({', '.join(roots)}); hangisinin kullanılacağı belirsiz")


def read_directory(end: EndRecord, layout: Layout, reader: SplitReader) -> list[int]:
    """Merkezî dizinin değdiği parçalar. Son parçaya sığmıyorsa ve önceki parçalar yoksa ne gerektiğini söyler."""
    cd_parts = list(layout.parts_for(end.cd_offset, end.cd_offset + end.cd_size)) if end.cd_size else [layout.count]
    missing = reader.problems(p for p in cd_parts if p != layout.count)
    if missing:
        raise ZipPlanError(
            f"Merkezî dizin son parçaya sığmıyor: {fmt_int(end.cd_offset)}. bayttan başlıyor, "
            f"{fmt_parts(cd_parts)}. parçalara yayılıyor. Önce şunlar indirilmeli (--parts-dir klasörüne): "
            + "; ".join(missing))
    return cd_parts


def make_plan(last: Path, parts: int | None = None, part_size: int | None = None,
              parts_dir: Path | None = None) -> Plan:
    if not last.is_file():
        raise ZipPlanError(f"Son parça bulunamadı: {last}")
    end = read_end_record(last)
    layout = compute_layout(last, end, parts, part_size)
    parts_dir = parts_dir or last.parent
    with SplitReader(layout, parts_dir, last) as reader:
        cd_parts = read_directory(end, layout, reader)
        entries = parse_central_directory(reader.read(end.cd_offset, end.cd_size), end.entries)
    set_entry_ends(entries, end.cd_offset)

    root = find_root([e.name for e in entries])
    wanted = tuple((f"{root}/{p}" if root else p) for p in PREFIXES)
    selected, blocking, unsafe_elsewhere, corrupt_elsewhere = [], [], [], 0
    seen: dict[str, str] = {}
    for e in entries:
        norm = e.name.replace("\\", "/")
        corrupt = e.offset >= end.cd_offset or e.end < e.min_end
        if not norm.startswith(wanted):
            reason = unsafe_reason(e.name) or ("sembolik bağ" if e.is_symlink else None)
            if reason:
                unsafe_elsewhere.append((e.name, reason))
            corrupt_elsewhere += corrupt
            continue
        rel = norm[len(root) + 1:] if root else norm
        reason = unsafe_reason(rel) or ("sembolik bağ" if e.is_symlink else None)
        if reason:
            blocking.append(f"güvensiz ad ({reason}): {e.name!r}")
        elif not e.is_dir and e.method not in SUPPORTED_METHODS:
            blocking.append(f"desteklenmeyen sıkıştırma yöntemi {e.method} "
                            f"({METHOD_NAMES.get(e.method, 'bilinmiyor')}): {e.name}")
        elif e.flags & FLAG_ENCRYPTED:
            blocking.append(f"şifreli girdi: {e.name}")
        elif corrupt:
            blocking.append(f"girdinin verisi bir sonraki girdiyle ya da merkezî dizinle örtüşüyor: {e.name}")
        key = rel.rstrip("/").casefold()  # Windows'ta büyük/küçük harf farkı aynı dosya
        if key in seen and not e.is_dir:
            blocking.append(f"aynı ad iki kez (büyük/küçük harf farkı dahil): {seen[key]!r}, {e.name!r}")
        seen.setdefault(key, e.name)
        selected.append(Selected(e, rel))

    needed = set(cd_parts)
    for s in selected:
        needed.update(layout.parts_for(s.entry.offset, s.entry.end))
    return Plan(layout, end, root, selected, cd_parts, sorted(needed), blocking, unsafe_elsewhere,
                corrupt_elsewhere)


# ---------- çıktı ----------

def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def fmt_size(n: int) -> str:
    for unit, scale in (("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1 << 10)):
        if n >= scale:
            return f"{n / scale:.2f} {unit}".replace(".", ",")
    return f"{n} bayt"


def fmt_parts(parts: list[int]) -> str:
    """[1, 2, 3, 6, 74] → "1–3, 6, 74"."""
    out, i = [], 0
    while i < len(parts):
        j = i
        while j + 1 < len(parts) and parts[j + 1] == parts[j] + 1:
            j += 1
        out.append(str(parts[i]) if i == j else f"{parts[i]}–{parts[j]}")
        i = j + 1
    return ", ".join(out)


def format_plan(plan: Plan, reader: SplitReader) -> str:
    lay, end = plan.layout, plan.end
    lines = [
        f"Parçalar: {lay.name(1)} … {lay.name(lay.count)} ({lay.count} adet)",
        (f"Parça boyutu: {fmt_int(lay.part_size)} bayt ({fmt_size(lay.part_size)}); son parça "
         f"{fmt_int(lay.last_size)} bayt ({fmt_size(lay.last_size)})"),
        (f"Arşiv: {fmt_int(lay.total)} bayt ({fmt_size(lay.total)}), {'ZIP64, ' if end.zip64 else ''}"
         f"{fmt_int(end.entries)} girdi"),
        f"Merkezî dizin: {fmt_size(end.cd_size)}, "
        + ("son parçada" if plan.cd_parts == [lay.count] else f"{fmt_parts(plan.cd_parts)}. parçalarda"),
        f"Kök klasör: {plan.root + '/' if plan.root else '(yok, arşiv kökü)'}",
        "",
        "İstenen girdiler:",
    ]
    for p in PREFIXES:
        group = [s.entry for s in plan.selected if s.rel.startswith(p)]
        files = [e for e in group if not e.is_dir]
        lines.append(f"  {plan.prefix(p)}: {fmt_int(len(files))} dosya, {fmt_int(len(group) - len(files))} klasör; "
                     f"sıkıştırılmış {fmt_size(sum(e.csize for e in files))}, "
                     f"açılmış {fmt_size(sum(e.usize for e in files))}")
    lines.append(f"  Toplam: {fmt_int(len(plan.selected))} girdi, açılmış "
                 f"{fmt_size(sum(s.entry.usize for s in plan.selected))} "
                 f"({fmt_int(sum(s.entry.usize for s in plan.selected))} bayt)")

    need = plan.required_parts
    have = [i for i in need if reader.problem(i) is None]
    lacking = [i for i in need if i not in have]
    lines += [
        "",
        f"Gereken parçalar ({len(need)}): {fmt_parts(need)}",
        f"  İndirilecek toplam: {fmt_size(sum(lay.size(i) for i in need))}",
        f"  Hazır ({len(have)}): {fmt_parts(have) or '-'}",
        f"  İndirilmesi gereken ({len(lacking)}): {fmt_parts(lacking) or '-'}",
    ]
    for i in lacking:
        lines.append(f"    {reader.problem(i)}")

    if plan.unsafe_elsewhere or plan.corrupt_elsewhere:
        lines += ["", "Uyarılar (istenen öneklerin dışında; bu girdiler diske yazılmaz):"]
        if plan.unsafe_elsewhere:
            lines.append(f"  {fmt_int(len(plan.unsafe_elsewhere))} güvensiz ad, ör.:")
            lines += [f"    {name!r} ({reason})" for name, reason in plan.unsafe_elsewhere[:EXAMPLES]]
        if plan.corrupt_elsewhere:
            lines.append(f"  {fmt_int(plan.corrupt_elsewhere)} girdinin konumu tutarsız")
    if plan.blocking:
        lines += ["", f"ENGELLEYEN SORUNLAR ({len(plan.blocking)}; extract bunlar varken çalışmaz):"]
        lines += [f"  {b}" for b in plan.blocking[:EXAMPLES * 4]]
        if len(plan.blocking) > EXAMPLES * 4:
            lines.append(f"  … ve {len(plan.blocking) - EXAMPLES * 4} sorun daha")
    return "\n".join(lines)


# ---------- çıkarma ----------

@dataclass(frozen=True)
class ExtractResult:
    written: int
    skipped: int       # önceki çalıştırmada tamamlanmış
    dirs: int
    unavailable: int = 0   # --available-only: verisi eldeki parçalarda olmadığı için atlanan dosya


IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg")


def is_image(s: Selected) -> bool:
    return s.rel.lower().endswith(IMAGE_SUFFIXES)


@dataclass(frozen=True)
class Availability:
    """--available-only: bayt aralığı tamamen eldeki parçaların içinde kalan girdiler ve kalmayanlar."""
    kept: list[Selected]
    unavailable: list[Selected]     # en az bir parçası eksik ya da boyutu yanlış (parça sınırına taşan dahil)
    used_parts: list[int]           # merkezî dizin ve kept girdilerinin parçaları
    missing_parts: list[int]        # unavailable girdilerin ihtiyaç duyduğu, elde olmayan parçalar


def select_available(plan: Plan, reader: SplitReader) -> Availability:
    ok = {i for i in plan.required_parts if reader.problem(i) is None}
    kept, unavailable, used, missing = [], [], set(plan.cd_parts), set()
    for s in plan.selected:
        if s.entry.is_dir:  # klasör girdisinde okunacak veri yok
            kept.append(s)
            continue
        parts = set(plan.layout.parts_for(s.entry.offset, s.entry.end))
        if parts <= ok:
            kept.append(s)
            used |= parts
        else:
            unavailable.append(s)
            missing |= parts - ok
    return Availability(kept, unavailable, sorted(used), sorted(missing))


def _inside(path: Path, out_resolved: Path) -> bool:
    """resolve() var olan bağlantı noktalarını (junction) ve sembolik bağları izler: dışarı çıkan yol yakalanır."""
    return path.resolve().is_relative_to(out_resolved)


def extract_entry(reader: SplitReader, entry: Entry, target: Path) -> None:
    """Yerel başlığa gider, veriyi akış hâlinde <hedef>.celeba_zip.tmp'ye açar, CRC32 ve boyutu doğrular, sonra
    asıl adına taşır. Hata ya da kesintide geçici dosya silinir; asıl ad yalnızca doğrulanmış dosyada oluşur."""
    e = entry
    (sig, _, _, method, _, _, _, _, _, name_len, extra_len) = LOCAL_HEADER.unpack(
        reader.read(e.offset, LOCAL_HEADER.size))
    if sig != LOCAL_SIG:
        raise ZipPlanError(f"Yerel başlık beklenen yerde değil: {e.name} ({fmt_int(e.offset)}. bayt)")
    if reader.read(e.offset + LOCAL_HEADER.size, name_len) != e.raw_name:
        raise ZipPlanError(f"Yerel başlıktaki ad merkezî dizindekinden farklı: {e.name}")
    if method != e.method or method not in SUPPORTED_METHODS:
        raise ZipPlanError(f"Sıkıştırma yöntemi tutarsız ya da desteklenmiyor ({method}): {e.name}")
    data_start = e.offset + LOCAL_HEADER.size + name_len + extra_len
    if data_start + e.csize > e.end:
        raise ZipPlanError(f"Girdinin verisi bir sonraki girdiyle örtüşüyor: {e.name}")

    tmp = target.with_name(target.name + TMP_SUFFIX)
    if tmp.is_symlink() or tmp.exists():  # önceki kesintiden kalan: baştan yazılır
        tmp.unlink()
    try:
        with tmp.open("xb") as f:
            crc = written = 0

            def emit(data: bytes) -> None:
                nonlocal crc, written
                written += len(data)
                if written > e.usize:  # beyan edilenden fazlası yazılmaz (zip bombası)
                    raise ZipPlanError(f"Açılan veri beyan edilen boyutu ({fmt_int(e.usize)} bayt) aşıyor: {e.name}")
                crc = zlib.crc32(data, crc)
                f.write(data)

            decomp = zlib.decompressobj(-15) if method == DEFLATED else None
            pos, remaining = data_start, e.csize
            while remaining:
                chunk = reader.read(pos, min(CHUNK, remaining))
                pos += len(chunk)
                remaining -= len(chunk)
                if decomp is None:
                    emit(chunk)
                    continue
                while chunk:
                    emit(decomp.decompress(chunk, CHUNK))
                    chunk = decomp.unconsumed_tail
            if decomp is not None:
                emit(decomp.flush())
                if not decomp.eof:
                    raise ZipPlanError(f"Deflate akışı yarım: {e.name}")
            if written != e.usize:
                raise ZipPlanError(f"Boyut uyuşmuyor: {e.name} ({fmt_int(written)} bayt, beklenen "
                                   f"{fmt_int(e.usize)})")
            if crc != e.crc:
                raise ZipPlanError(f"CRC32 uyuşmuyor: {e.name} ({crc:08x}, beklenen {e.crc:08x}); ilgili parça "
                                   "bozuk indirilmiş olabilir")
        os.replace(tmp, target)
    except zlib.error as err:
        tmp.unlink(missing_ok=True)
        raise ZipPlanError(f"Deflate verisi bozuk: {e.name} ({err}); ilgili parça bozuk indirilmiş olabilir") from err
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def extract(plan: Plan, reader: SplitReader, out: Path, log=None, available_only: bool = False) -> ExtractResult:
    """İstenen öneklerdeki girdileri kök klasörü atarak <out> altına çıkarır. Önce her şeyi denetler (engelleyen
    sorunlar, eksik ya da boyutu yanlış parçalar, boş alan), sonra yazar. Tamamlanmış dosyalar atlanır.

    available_only: eksik parçada durmak yerine yalnızca bayt aralığı tamamen eldeki parçalarda kalan girdiler
    çıkarılır, diğerleri sayılıp atlanır. Engelleyen sorunlar bu durumda da çıkarmayı durdurur."""
    if plan.blocking:
        raise ZipPlanError("Arşivde engelleyen sorunlar var, hiçbir şey çıkarılmadı:\n  "
                           + "\n  ".join(plan.blocking[:EXAMPLES * 4]))
    if available_only:
        avail = select_available(plan, reader)
        selected, unavailable = avail.kept, len([s for s in avail.unavailable if not s.entry.is_dir])
    else:
        problems = reader.problems(plan.required_parts)
        if problems:
            raise ZipPlanError("Gereken parçalar hazır değil, hiçbir şey çıkarılmadı:\n  " + "\n  ".join(problems))
        selected, unavailable = plan.selected, 0

    out.mkdir(parents=True, exist_ok=True)
    out_resolved = out.resolve()
    todo, skipped, dirs = [], 0, 0
    for s in sorted(selected, key=lambda s: s.entry.offset):
        target = out.joinpath(*s.rel.rstrip("/").split("/"))
        if not _inside(target, out_resolved):
            raise ZipPlanError(f"Hedef --out dışına çıkıyor, durduruldu: {s.entry.name!r}")
        if s.entry.is_dir:
            dirs += 1
            continue
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ZipPlanError(f"Hedef düz bir dosya değil: {target}")
        if target.is_file():
            if target.stat().st_size == s.entry.usize:
                skipped += 1
                continue
            raise ZipPlanError(f"Dosya var ama boyutu arşivdekinden farklı, üzerine yazılmaz: {target}")
        todo.append((s, target))

    need = sum(s.entry.usize for s, _ in todo)
    free = shutil.disk_usage(out_resolved).free
    if need > free:
        raise ZipPlanError(f"Boş alan yetmiyor: {fmt_size(need)} gerekiyor, {fmt_size(free)} boş")
    if log:
        log(f"{fmt_int(len(todo))} dosya çıkarılacak ({fmt_size(need)}), {fmt_int(skipped)} dosya zaten tamam")

    for s in sorted(selected, key=lambda s: s.entry.offset):
        if s.entry.is_dir:
            target = out.joinpath(*s.rel.rstrip("/").split("/"))
            target.mkdir(parents=True, exist_ok=True)
    for n, (s, target) in enumerate(todo, 1):
        target.parent.mkdir(parents=True, exist_ok=True)
        if not _inside(target.parent, out_resolved):
            raise ZipPlanError(f"Hedef klasör --out dışına çıkıyor, durduruldu: {target.parent}")
        extract_entry(reader, s.entry, target)
        if log and (n % 1000 == 0 or n == len(todo)):
            log(f"  {fmt_int(n)}/{fmt_int(len(todo))}")
    return ExtractResult(len(todo), skipped, dirs, unavailable)


# ---------- komut satırı ----------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m deney1.celeba_zip", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--last", type=Path, required=True, help="son parça (ör. …\\CelebA_Spoof.zip.074)")
        p.add_argument("--parts", type=int, help="parça sayısı (denetim için; varsayılan son parçanın numarası)")
        p.add_argument("--part-size", type=int, help="parça boyutu, bayt (denetim için; arşivden hesaplanır)")
        p.add_argument("--parts-dir", type=Path, help="diğer parçaların klasörü (varsayılan son parçanın klasörü)")

    common(sub.add_parser("plan", help="gereken parçaları listele (yalnızca son parça yeterli)"))
    ex = sub.add_parser("extract", help="test kısmını --out altına çıkar (yalnızca gereken parçalar)")
    common(ex)
    ex.add_argument("--out", type=Path, required=True,
                    help="çıktı klasörü, repo dışında (score_images'ın --root'u: <out>/Data/test, <out>/metas)")
    ex.add_argument("--available-only", action="store_true",
                    help="eksik parçada durma: yalnızca bayt aralığı tamamen eldeki parçalarda kalan girdileri çıkar, "
                         "diğerlerini say ve atla")
    return parser


def format_availability(avail: Availability) -> str:
    """--available-only özeti: çıkarılan (zaten tamam olanlar dahil) ve atlanan görüntüler, kullanılan parçalar."""
    kept_files = [s for s in avail.kept if not s.entry.is_dir]
    lines = [
        (f"Yalnızca eldeki parçalar (--available-only): {fmt_int(sum(map(is_image, kept_files)))} görüntü "
         f"({fmt_int(len(kept_files))} dosya) çıkarılıyor, {fmt_int(sum(map(is_image, avail.unavailable)))} "
         f"görüntü ({fmt_int(len(avail.unavailable))} dosya) eksik parça nedeniyle atlanıyor."),
        f"Kullanılan parçalar ({len(avail.used_parts)}): {fmt_parts(avail.used_parts)}",
    ]
    if avail.missing_parts:
        lines.append(f"Atlananlar için gereken, elde olmayan parçalar ({len(avail.missing_parts)}): "
                     f"{fmt_parts(avail.missing_parts)}")
    label = str(LABEL_FILE)
    if any(s.rel == label for s in avail.unavailable):
        lines.append(f"UYARI: {label} atlanıyor; o olmadan score_images çalışmaz. Gerektirdiği parçayı indirin.")
    return "\n".join(lines)




def check_out(out: Path, parts_dir: Path) -> str | None:
    # score_images'taki kuralın aynısı; burada içe aktarılır, plan komutu ağır paketleri yüklemesin.
    from deney1 import score_images

    if score_images.is_inside(out, score_images.REPO_ROOT):
        return f"Çıktı repo içinde olamaz: {out}"
    o, p = out.resolve(), parts_dir.resolve()
    if o.is_relative_to(p) or p.is_relative_to(o):
        return f"--out ile parça klasörü iç içe olamaz: {out}, {parts_dir}"
    return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows'ta dosyaya yönlendirmede Türkçe karakter çökmesin
        stream.reconfigure(encoding="utf-8")
    parts_dir = args.parts_dir or args.last.parent
    try:
        if args.command == "extract":
            problem = check_out(args.out, parts_dir)
            if problem:
                print(problem, file=sys.stderr)
                return 2
        plan = make_plan(args.last, args.parts, args.part_size, parts_dir)
        with SplitReader(plan.layout, parts_dir, args.last) as reader:
            if args.command == "plan":
                print(format_plan(plan, reader))
                return 0
            if args.available_only:
                print(format_availability(select_available(plan, reader)))
            result = extract(plan, reader, args.out, log=lambda m: print(m, file=sys.stderr),
                             available_only=args.available_only)
    except ZipPlanError as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Yarıda kesildi. Aynı komutla yeniden çalıştırınca tamamlanmış dosyalar atlanır.", file=sys.stderr)
        return 130
    print(f"Çıkarılan {fmt_int(result.written)} dosya, zaten tamam {fmt_int(result.skipped)}, "
          f"klasör girdisi {fmt_int(result.dirs)}. Hepsinin CRC32'si doğrulandı.")
    if args.available_only:
        print(f"Eksik parça nedeniyle atlanan {fmt_int(result.unavailable)} dosya; diskte olanlarla skorlamak için "
              "score_images --only-present.")
    print(f"Sonraki adım: python -m deney1.score_images --root {args.out} --summary")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
