"""D6 celeba_zip testleri için bellekte zip üretimi ve 7-Zip tarzı bölme (.001, .002 …). Gerçek veri yok.

build_zip, zipfile'ın yazamadığı durumları da üretebilmek için küçük bir zip yazıcısı: ZIP64 EOCD + locator ve
merkezî dizinde 0xFFFFFFFF + ZIP64 ek alanı (zip64=True), veri tanımlayıcısı, istenen ad ve öznitelikler.
Ürettiği arşivin doğruluğu testlerde standart zipfile ile okunarak da kontrol edilir.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

LOCAL = struct.Struct("<IHHHHHIIIHH")
CENTRAL = struct.Struct("<IHHHHHHIIIHHHHHII")
U32 = 0xFFFFFFFF
CD_KEY = "<merkezi-dizin>"  # build_zip'in aralıklarında merkezî dizin


@dataclass
class Item:
    name: str | bytes
    data: bytes = b""
    method: int = 8               # 0 stored, 8 deflate; başka bir sayı: veri sıkıştırılmadan o yöntemle beyan edilir
    flags: int = 0
    made_by: int = 20             # üst bayt işletim sistemi (3 = Unix)
    external_attr: int = 0
    descriptor: bool = False      # yerel başlıkta boyutlar 0, veriden sonra veri tanımlayıcısı
    crc: int | None = None        # bozuk CRC beyan etmek için
    usize: int | None = None      # yanlış açılmış boyut beyan etmek için (zip bombası)


def build_zip(items: list[Item], zip64: bool = False, comment: bytes = b"") -> tuple[bytes, dict[str, tuple[int, int]]]:
    """Arşiv baytları ve her girdinin gerçek [başlangıç, bitiş) aralığı (yerel başlık … veri tanımlayıcısı);
    merkezî dizinin aralığı CD_KEY anahtarında."""
    out, cd, spans = bytearray(), bytearray(), {}
    version = 45 if zip64 else 20
    for it in items:
        raw = it.name.encode("utf-8") if isinstance(it.name, str) else it.name
        if it.method == 8:
            c = zlib.compressobj(6, zlib.DEFLATED, -15)
            comp = c.compress(it.data) + c.flush()
        else:
            comp = it.data
        crc = zlib.crc32(it.data) if it.crc is None else it.crc
        size = len(it.data) if it.usize is None else it.usize
        flags = it.flags | 0x0800 | (0x0008 if it.descriptor else 0)
        offset = len(out)

        if zip64:
            l_cs = l_us = U32
            l_extra = struct.pack("<HHQQ", 1, 16, size, len(comp))
        else:
            l_cs, l_us, l_extra = len(comp), size, b""
        l_crc = crc
        if it.descriptor:
            l_crc, l_cs, l_us = 0, (U32 if zip64 else 0), (U32 if zip64 else 0)
        out += LOCAL.pack(0x04034B50, version, flags, it.method, 0, 0x21, l_crc, l_cs, l_us, len(raw), len(l_extra))
        out += raw + l_extra + comp
        if it.descriptor:
            fmt = "<IIQQ" if zip64 else "<IIII"
            out += struct.pack(fmt, 0x08074B50, crc, len(comp), size)
        spans[raw.decode("utf-8", "replace")] = (offset, len(out))

        if zip64:
            c_cs = c_us = c_off = U32
            c_extra = struct.pack("<HHQQQ", 1, 24, size, len(comp), offset)
        else:
            c_cs, c_us, c_off, c_extra = len(comp), size, offset, b""
        cd += CENTRAL.pack(0x02014B50, it.made_by, version, flags, it.method, 0, 0x21, crc, c_cs, c_us, len(raw),
                           len(c_extra), 0, 0, 0, it.external_attr, c_off)
        cd += raw + c_extra

    cd_offset = len(out)
    out += cd
    spans[CD_KEY] = (cd_offset, len(out))
    n = len(items)
    if zip64:
        record = len(out)
        out += struct.pack("<IQHHIIQQQQ", 0x06064B50, 44, 45, 45, 0, 0, n, n, len(cd), cd_offset)
        out += struct.pack("<IIQI", 0x07064B50, 0, record, 1)
        out += struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, 0xFFFF, 0xFFFF, U32, U32, len(comment)) + comment
    else:
        out += struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, n, n, len(cd), cd_offset, len(comment)) + comment
    return bytes(out), spans


def split(data: bytes, part_size: int, folder: Path, stem: str = "CelebA_Spoof.zip") -> list[Path]:
    """7-Zip'in "bölümlere ayır" çıktısı gibi: eşit parçalar, sonuncusu kısa olabilir."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, start in enumerate(range(0, len(data), part_size), 1):
        p = folder / f"{stem}.{i:03d}"
        p.write_bytes(data[start:start + part_size])
        paths.append(p)
    return paths


def expected_parts(spans: list[tuple[int, int]], part_size: int, count: int) -> set[int]:
    """Aralıkların değdiği parçalar (1'den), aracın hesabından bağımsız."""
    parts = set()
    for start, end in spans:
        parts.update(range(start // part_size + 1, min((end - 1) // part_size + 1, count) + 1))
    return parts
