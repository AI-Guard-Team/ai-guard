"""D6: bölünmüş CelebA-Spoof zip'inden yalnızca test kısmı (celeba_zip). Sentetik arşivler, gerçek veri yok."""

import io
import json
import random
import zipfile

import pytest
from zip_helpers import CD_KEY, Item, build_zip, expected_parts, split

from deney1 import celeba_zip as cz

ROOT = "CelebA_Spoof"
# score_images --summary'nin okuyabildiği etiketler (celeba_spoof.py: 44 eleman, [40] tür … [43] canlı/sahte).
LABEL_JSON = json.dumps({
    "Data/test/10/live/a.png": [0] * 44,
    "Data/test/11/spoof/b.png": [0] * 40 + [9, 4, 2, 1],
}).encode()


def blob(n: int, seed: int) -> bytes:
    """Sıkıştırılamayan bayt dizisi: girdiler parçalara yayılsın."""
    return random.Random(seed).randbytes(n)


def dataset_items(root: str = ROOT, method: int = 8, descriptor: bool = False) -> list[Item]:
    """Önce ve sonra eğitim verisi, ortada test: gereken parçalar tümünün alt kümesi olsun."""
    def item(name, data):
        return Item(f"{root}/{name}" if root else name, data, method=method, descriptor=descriptor)
    return [
        item("Data/train/1/live/t1.png", blob(5000, 1)),
        item("Data/train/1/live/t2.png", blob(5000, 2)),
        item("Data/test/", b""),
        item("Data/test/10/live/a.png", blob(3000, 3)),
        item("Data/test/10/live/a_BB.txt", b"12 34 56 78 0.99\n"),
        item("Data/test/11/spoof/b.png", blob(2500, 4)),
        item("metas/intra_test/test_label.json", LABEL_JSON),
        item("metas/protocol/train.txt", blob(4000, 5)),
        item("Data/train/2/spoof/t3.png", blob(6000, 6)),
    ]


SELECTED = {"Data/test/", "Data/test/10/live/a.png", "Data/test/10/live/a_BB.txt", "Data/test/11/spoof/b.png",
            "metas/intra_test/test_label.json"}


def make_parts(tmp_path, items=None, part_size=4096, zip64=False, only_last=True, folder="parts"):
    """Arşivi üretir ve böler; only_last ise klasörde yalnızca son parça kalır. (son parça, aralıklar, veri)."""
    data, spans = build_zip(items or dataset_items(), zip64=zip64)
    paths = split(data, part_size, tmp_path / folder)
    if only_last:
        for p in paths[:-1]:
            p.unlink()
    return paths[-1], spans, data


def wanted_parts(spans, part_size, count, root=ROOT):
    keys = [CD_KEY] + [f"{root}/{n}" for n in SELECTED]
    return expected_parts([spans[k] for k in keys], part_size, count)


# ---------- test yardımcısının kendisi ----------

@pytest.mark.parametrize("zip64", [False, True])
@pytest.mark.parametrize("descriptor", [False, True])
def test_helper_archive_is_valid_zip(zip64, descriptor):
    items = dataset_items(descriptor=descriptor)
    data, _ = build_zip(items, zip64=zip64)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        assert z.read(f"{ROOT}/Data/test/11/spoof/b.png") == items[5].data


# ---------- plan ----------

@pytest.mark.parametrize("zip64", [False, True])
@pytest.mark.parametrize("descriptor", [False, True])
@pytest.mark.parametrize("method", [0, 8])
def test_plan_finds_parts_from_last_part_only(tmp_path, zip64, descriptor, method):
    last, spans, data = make_parts(tmp_path, dataset_items(method=method, descriptor=descriptor), zip64=zip64)
    assert len(list(last.parent.iterdir())) == 1  # yalnızca son parça

    plan = cz.make_plan(last)

    count = -(-len(data) // 4096)
    assert plan.layout.count == count and plan.layout.part_size == 4096
    assert plan.layout.total == len(data)
    assert plan.end.zip64 is zip64
    assert plan.root == ROOT
    assert {s.rel for s in plan.selected} == SELECTED
    assert set(plan.required_parts) == wanted_parts(spans, 4096, count)
    assert set(plan.required_parts) < set(range(1, count + 1))  # eğitim verisinin bir kısmı gerekmiyor
    assert plan.blocking == [] and plan.unsafe_elsewhere == []
    for s in plan.selected:
        start, end = spans[f"{ROOT}/{s.rel}"]
        assert (s.entry.offset, s.entry.end) == (start, end)


def test_plan_on_zipfile_archive(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for it in dataset_items():
            z.writestr(it.name, it.data)
    paths = split(buf.getvalue(), 3000, tmp_path / "parts")
    for p in paths[:-1]:
        p.unlink()
    plan = cz.make_plan(paths[-1], parts=len(paths))
    assert plan.root == ROOT and plan.layout.part_size == 3000
    assert {s.rel for s in plan.selected} == SELECTED


def test_plan_part_size_option(tmp_path):
    last, _, _ = make_parts(tmp_path)
    assert cz.make_plan(last, part_size=4096).layout.part_size == 4096
    with pytest.raises(cz.ZipPlanError, match="--part-size"):
        cz.make_plan(last, part_size=4000)


def test_plan_wrong_part_count(tmp_path):
    last, _, _ = make_parts(tmp_path)
    with pytest.raises(cz.ZipPlanError, match="--parts"):
        cz.make_plan(last, parts=99)
    # Son parçanın numarası yanlışsa parça boyutu çoğunlukla tam bölünmez (bölündüğünde yakalanamaz; extract'ta
    # parça boyutları denetlenir).
    start = cz.read_end_record(last).last_start
    number = next(n for n in range(2, 50) if start % (n - 1))
    wrong = last.with_name(f"CelebA_Spoof.zip.{number:03d}")
    last.rename(wrong)
    with pytest.raises(cz.ZipPlanError, match="Parça boyutu hesaplanamadı|büyük"):
        cz.make_plan(wrong)


def test_plan_not_a_last_part(tmp_path):
    p = tmp_path / "CelebA_Spoof.zip.074"
    p.write_bytes(blob(1000, 9))
    with pytest.raises(cz.ZipPlanError, match="EOCD bulunamadı"):
        cz.make_plan(p)


def test_plan_needs_previous_part_when_directory_spills(tmp_path):
    many = dataset_items() + [Item(f"{ROOT}/Data/train/9/live/{'x' * 80}{i}.png", b"z" * 10) for i in range(40)]
    data, _ = build_zip(many, zip64=True)
    cd_start = build_zip(many, zip64=True)[1][CD_KEY][0]
    part_size = 2048
    paths = split(data, part_size, tmp_path / "parts")
    first_cd_part = cd_start // part_size + 1
    assert first_cd_part < len(paths)  # merkezî dizin gerçekten önceki parçaya taşıyor
    keep = set(paths[first_cd_part - 1:])
    for p in paths:
        if p not in keep:
            p.unlink()
    removed = paths[first_cd_part - 1]
    hidden = removed.with_suffix(".yedek")
    removed.rename(hidden)

    with pytest.raises(cz.ZipPlanError, match=f"sığmıyor.*{removed.name} eksik"):
        cz.make_plan(paths[-1])

    hidden.rename(removed)
    plan = cz.make_plan(paths[-1])
    assert plan.cd_parts[0] == first_cd_part
    assert {s.rel for s in plan.selected} == SELECTED


def test_plan_reports_wrong_size_part(tmp_path):
    last, _, _ = make_parts(tmp_path, only_last=False)
    plan = cz.make_plan(last)
    with cz.SplitReader(plan.layout, last.parent, last) as reader:
        first = plan.required_parts[0]
        reader.path(first).write_bytes(b"yarim")
        assert "boyutu 5 bayt" in reader.problem(first)


# ---------- kök klasör ----------

def test_root_name_read_from_archive(tmp_path):
    last, _, _ = make_parts(tmp_path, dataset_items(root="Baska_Ad"))
    plan = cz.make_plan(last)
    assert plan.root == "Baska_Ad"
    assert {s.rel for s in plan.selected} == SELECTED


def test_archive_without_root_folder(tmp_path):
    last, _, _ = make_parts(tmp_path, dataset_items(root=""))
    plan = cz.make_plan(last)
    assert plan.root == ""
    assert {s.rel for s in plan.selected} == SELECTED


def test_missing_prefix_is_an_error(tmp_path):
    items = [it for it in dataset_items() if "intra_test" not in it.name]
    last, _, _ = make_parts(tmp_path, items)
    with pytest.raises(cz.ZipPlanError, match="kök klasör yok"):
        cz.make_plan(last)


def test_two_candidate_roots_is_an_error(tmp_path):
    last, _, _ = make_parts(tmp_path, dataset_items() + dataset_items(root="Kopya"), part_size=1 << 20)
    with pytest.raises(cz.ZipPlanError, match="Birden fazla aday"):
        cz.make_plan(last)


# ---------- güvensiz adlar ve desteklenmeyen girdiler ----------

@pytest.mark.parametrize("name, ok", [
    ("Data/test/1/live/a.png", True),
    ("Data/test/", True),
    ("Data/test/../../evil.txt", False),
    ("Data\\test\\..\\..\\evil.txt", False),
    ("/etc/passwd", False),
    ("\\\\sunucu\\pay\\x", False),
    ("C:/Windows/x.txt", False),
    ("C:x.txt", False),
    ("Data/test/a.png:gizli", False),
    ("Data/test/CON", False),
    ("Data/test/nul.txt", False),
    ("Data/test/a.png.", False),
    ("Data/test/a.png ", False),
    ("Data//test/a.png", False),
    ("Data/./test/a.png", False),
    ("Data/test/a\x00.png", False),
    ("Data/test/a?.png", False),
    ("", False),
])
def test_unsafe_reason(name, ok):
    assert (cz.unsafe_reason(name) is None) is ok


def test_unsafe_name_in_wanted_prefix_blocks(tmp_path):
    items = dataset_items() + [Item(f"{ROOT}/Data/test/../../../kacak.txt", b"x")]
    last, _, _ = make_parts(tmp_path, items)
    plan = cz.make_plan(last)
    assert any("güvensiz ad" in b and "kacak" in b for b in plan.blocking)


def test_symlink_in_wanted_prefix_blocks(tmp_path):
    link = Item(f"{ROOT}/Data/test/10/live/bag.png", b"../../../../Windows", made_by=3 << 8,
                external_attr=0o120777 << 16)
    last, _, _ = make_parts(tmp_path, dataset_items() + [link])
    plan = cz.make_plan(last)
    assert any("sembolik bağ" in b for b in plan.blocking)


def test_unsafe_names_elsewhere_only_warn(tmp_path, capsys):
    items = dataset_items() + [Item(f"../kacak{i}.txt", b"x") for i in range(7)] + [Item("C:/x.txt", b"y")]
    last, _, _ = make_parts(tmp_path, items)
    plan = cz.make_plan(last)
    assert plan.blocking == []
    assert len(plan.unsafe_elsewhere) == 8
    assert cz.main(["plan", "--last", str(last)]) == 0
    out = capsys.readouterr().out
    assert "8 güvensiz ad" in out
    assert out.count("kacak") == cz.EXAMPLES  # yalnızca ilk birkaç örnek


def test_unsupported_method_blocks_only_in_wanted_prefix(tmp_path):
    items = dataset_items()
    items[5].method = 12          # Data/test/11/spoof/b.png → bzip2
    items[0].method = 14          # eğitim verisi → lzma; istenmiyor, sorun değil
    last, _, _ = make_parts(tmp_path, items)
    plan = cz.make_plan(last)
    assert len(plan.blocking) == 1 and "bzip2" in plan.blocking[0] and "b.png" in plan.blocking[0]


def test_encrypted_entry_blocks(tmp_path):
    items = dataset_items()
    items[3].flags = 0x0001
    last, _, _ = make_parts(tmp_path, items)
    assert any("şifreli" in b for b in cz.make_plan(last).blocking)


def test_case_insensitive_duplicate_blocks(tmp_path):
    items = dataset_items() + [Item(f"{ROOT}/Data/test/10/live/A.PNG", b"x")]
    last, _, _ = make_parts(tmp_path, items)
    assert any("aynı ad iki kez" in b for b in cz.make_plan(last).blocking)


# ---------- komut satırı ve biçim ----------

def test_cli_plan_output(tmp_path, capsys):
    last, spans, data = make_parts(tmp_path, zip64=True)
    count = -(-len(data) // 4096)
    assert cz.main(["plan", "--last", str(last), "--parts", str(count)]) == 0
    out = capsys.readouterr().out
    assert f"Kök klasör: {ROOT}/" in out
    assert "Parça boyutu: 4.096 bayt" in out
    assert f"Gereken parçalar ({len(wanted_parts(spans, 4096, count))})" in out
    assert f"Hazır (1): {count}" in out


def test_cli_plan_error_exit_code(tmp_path, capsys):
    assert cz.main(["plan", "--last", str(tmp_path / "yok.zip.074")]) == 2
    assert "Son parça bulunamadı" in capsys.readouterr().err


def test_fmt_parts():
    assert cz.fmt_parts([1, 2, 3, 6, 8, 9, 74]) == "1–3, 6, 8–9, 74"
    assert cz.fmt_parts([]) == ""


# ---------- extract ----------

def prepare(tmp_path, items=None, zip64=False, part_size=4096):
    """Arşivi böler, plan çıkarır ve klasörde yalnızca gereken parçaları bırakır (gerçek kullanımdaki gibi)."""
    items = items or dataset_items()
    last, _, _ = make_parts(tmp_path, items, part_size=part_size, zip64=zip64, only_last=False)
    plan = cz.make_plan(last)
    for p in last.parent.iterdir():
        if int(p.suffix[1:]) not in plan.required_parts:
            p.unlink()
    assert len(list(last.parent.iterdir())) < plan.layout.count  # gerçekten eksik parça var
    return last, plan, items


def run_extract(plan, last, out):
    with cz.SplitReader(plan.layout, last.parent, last) as reader:
        return cz.extract(plan, reader, out)


def files_under(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


EXPECTED_FILES = sorted(n for n in SELECTED if not n.endswith("/"))


@pytest.mark.parametrize("zip64", [False, True])
@pytest.mark.parametrize("descriptor", [False, True])
@pytest.mark.parametrize("method", [0, 8])
def test_extract_content_and_crc(tmp_path, zip64, descriptor, method):
    items = dataset_items(method=method, descriptor=descriptor)
    last, plan, _ = prepare(tmp_path, items, zip64=zip64)
    out = tmp_path / "out"

    result = run_extract(plan, last, out)

    assert result == cz.ExtractResult(written=4, skipped=0, dirs=1)
    assert files_under(out) == EXPECTED_FILES  # kök klasör atıldı, eğitim verisi ve geçici dosya yok
    by_name = {it.name: it.data for it in items}
    for rel in EXPECTED_FILES:
        assert (out / rel).read_bytes() == by_name[f"{ROOT}/{rel}"]
    assert (out / "Data" / "test").is_dir()


def test_extract_then_score_images_summary(tmp_path, capsys):
    from deney1 import score_images

    last, plan, _ = prepare(tmp_path)
    out = tmp_path / "celeba-spoof"
    run_extract(plan, last, out)
    assert score_images.main(["--root", str(out), "--summary"]) == 0
    assert "Toplam 2 görüntü: canlı 1, sahte 1" in capsys.readouterr().out


def test_extract_missing_part_names_it_and_writes_nothing(tmp_path):
    last, plan, _ = prepare(tmp_path)
    missing = last.parent / plan.layout.name(plan.required_parts[0])
    missing.unlink()
    out = tmp_path / "out"
    with pytest.raises(cz.ZipPlanError, match=f"{missing.name} eksik"):
        run_extract(plan, last, out)
    assert not out.exists() or files_under(out) == []


def test_extract_truncated_part_is_refused(tmp_path):
    last, plan, _ = prepare(tmp_path)
    part = last.parent / plan.layout.name(plan.required_parts[0])
    part.write_bytes(part.read_bytes()[:-10])
    with pytest.raises(cz.ZipPlanError, match="boyutu"):
        run_extract(plan, last, tmp_path / "out")


@pytest.mark.parametrize("method", [0, 8])
def test_extract_corrupt_data_fails_without_leaving_files(tmp_path, method):
    items = dataset_items(method=method)
    last, plan, _ = prepare(tmp_path, items)
    entry = next(s.entry for s in plan.selected if s.rel.endswith("b.png"))
    # b.png'nin verisinin ortasındaki bir baytı boz (parçanın içindeki yerinde).
    pos = entry.offset + 30 + len(entry.raw_name) + entry.csize // 2
    part = last.parent / plan.layout.name(plan.layout.part_of(pos))
    data = bytearray(part.read_bytes())
    data[pos - plan.layout.start(plan.layout.part_of(pos))] ^= 0xFF
    part.write_bytes(bytes(data))
    out = tmp_path / "out"

    with pytest.raises(cz.ZipPlanError, match="CRC32|Deflate|Boyut"):
        run_extract(plan, last, out)
    assert not (out / "Data/test/11/spoof/b.png").exists()
    assert not any(p.name.endswith(cz.TMP_SUFFIX) for p in out.rglob("*"))


def test_extract_wrong_declared_crc(tmp_path):
    items = dataset_items()
    items[3].crc = 0x12345678
    last, plan, _ = prepare(tmp_path, items)
    with pytest.raises(cz.ZipPlanError, match="CRC32 uyuşmuyor.*a.png"):
        run_extract(plan, last, tmp_path / "out")


def test_extract_stops_when_data_exceeds_declared_size(tmp_path):
    items = dataset_items()
    items[5].usize = 100  # beyan 100 bayt, gerçek 2500 (zip bombası)
    last, plan, _ = prepare(tmp_path, items)
    out = tmp_path / "out"
    with pytest.raises(cz.ZipPlanError, match="aşıyor"):
        run_extract(plan, last, out)
    assert not (out / "Data/test/11/spoof/b.png").exists()


@pytest.mark.parametrize("bad", [
    "Data/test/../../../kacak.txt",
    "Data/test/..\\..\\..\\kacak.txt",
    "Data/test/C:kacak.txt",
    "Data/test/a.png:kacak",
])
def test_extract_path_traversal_rejected(tmp_path, bad):
    items = dataset_items() + [Item(f"{ROOT}/{bad}", b"kacak")]
    last, plan, _ = prepare(tmp_path, items)
    out = tmp_path / "a" / "out"
    with pytest.raises(cz.ZipPlanError, match="engelleyen"):
        run_extract(plan, last, out)
    assert not any("kacak" in p.name for p in tmp_path.rglob("*"))
    assert not out.exists() or files_under(out) == []


def test_extract_symlink_entry_rejected(tmp_path):
    link = Item(f"{ROOT}/Data/test/10/live/bag", b"C:/Windows", made_by=3 << 8, external_attr=0o120777 << 16)
    last, plan, _ = prepare(tmp_path, dataset_items() + [link])
    with pytest.raises(cz.ZipPlanError, match="sembolik bağ"):
        run_extract(plan, last, tmp_path / "out")
    assert not (tmp_path / "out" / "Data/test/10/live/bag").exists()


def test_extract_ignores_unsafe_names_outside_prefixes(tmp_path):
    items = dataset_items() + [Item("../kacak.txt", b"x"), Item(f"{ROOT}/Data/train/../../kacak2.txt", b"y")]
    last, plan, _ = prepare(tmp_path, items, part_size=8192)
    out = tmp_path / "out"
    run_extract(plan, last, out)
    assert files_under(out) == EXPECTED_FILES
    assert not any("kacak" in p.name for p in tmp_path.rglob("*"))


def test_extract_refuses_junction_out_of_out(tmp_path):
    _winapi = pytest.importorskip("_winapi")
    last, plan, _ = prepare(tmp_path)
    out, elsewhere = tmp_path / "out", tmp_path / "baska"
    out.mkdir()
    elsewhere.mkdir()
    _winapi.CreateJunction(str(elsewhere), str(out / "Data"))
    with pytest.raises(cz.ZipPlanError, match="--out dışına"):
        run_extract(plan, last, out)
    assert list(elsewhere.iterdir()) == []


def test_extract_resumes_after_interruption(tmp_path, monkeypatch):
    last, plan, items = prepare(tmp_path)
    out = tmp_path / "out"
    real = cz.extract_entry
    calls = []

    def interrupted(reader, entry, target):
        calls.append(entry.name)
        if len(calls) == 3:  # üçüncü dosyada kesinti: yarım geçici dosya kalır
            target.with_name(target.name + cz.TMP_SUFFIX).write_bytes(b"yarim")
            raise KeyboardInterrupt
        real(reader, entry, target)

    monkeypatch.setattr(cz, "extract_entry", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run_extract(plan, last, out)
    assert len(files_under(out)) == 3  # 2 tamamlanmış dosya + yarım geçici dosya
    monkeypatch.setattr(cz, "extract_entry", real)

    result = run_extract(plan, last, out)

    assert result == cz.ExtractResult(written=2, skipped=2, dirs=1)
    assert files_under(out) == EXPECTED_FILES  # yarım geçici dosya baştan yazıldı ve taşındı
    by_name = {it.name: it.data for it in items}
    for rel in EXPECTED_FILES:
        assert (out / rel).read_bytes() == by_name[f"{ROOT}/{rel}"]
    assert run_extract(plan, last, out) == cz.ExtractResult(written=0, skipped=4, dirs=1)


def test_extract_does_not_overwrite_different_file(tmp_path):
    last, plan, _ = prepare(tmp_path)
    out = tmp_path / "out"
    target = out / "Data/test/10/live/a.png"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"baska dosya")
    with pytest.raises(cz.ZipPlanError, match="üzerine yazılmaz"):
        run_extract(plan, last, out)
    assert target.read_bytes() == b"baska dosya"


# ---------- extract komut satırı ----------

def test_cli_extract(tmp_path, capsys):
    last, _, _ = prepare(tmp_path)
    out = tmp_path / "celeba-spoof"
    assert cz.main(["extract", "--parts-dir", str(last.parent), "--last", str(last), "--out", str(out)]) == 0
    assert "Çıkarılan 4 dosya" in capsys.readouterr().out
    assert files_under(out) == EXPECTED_FILES


def test_cli_extract_refuses_out_inside_repo(tmp_path, capsys):
    from deney1.score_images import REPO_ROOT

    last, _, _ = prepare(tmp_path)
    out = REPO_ROOT / "vision" / "_celeba_zip_test_cikti"
    assert cz.main(["extract", "--last", str(last), "--out", str(out)]) == 2
    assert "repo içinde" in capsys.readouterr().err
    assert not out.exists()


def test_cli_extract_refuses_out_in_parts_dir(tmp_path, capsys):
    last, _, _ = prepare(tmp_path)
    assert cz.main(["extract", "--last", str(last), "--out", str(last.parent / "cikti")]) == 2
    assert "iç içe" in capsys.readouterr().err


def test_cli_extract_missing_part_exit_code(tmp_path, capsys):
    last, plan, _ = prepare(tmp_path)
    (last.parent / plan.layout.name(plan.required_parts[0])).unlink()
    assert cz.main(["extract", "--last", str(last), "--out", str(tmp_path / "out")]) == 2
    err = capsys.readouterr().err
    assert "hazır değil" in err and plan.layout.name(plan.required_parts[0]) in err

# ---------- extract --available-only ----------

def drop_part_under_spanning_entry(plan, last):
    """Parça sınırına taşan bir test dosyasının son parçasını siler; (silinen parça, o girdi)."""
    for s in plan.selected:
        parts = list(plan.layout.parts_for(s.entry.offset, s.entry.end))
        if not s.entry.is_dir and len(parts) > 1 and parts[-1] not in plan.cd_parts:
            (last.parent / plan.layout.name(parts[-1])).unlink()
            return parts, s
    raise AssertionError("sınıra taşan test dosyası yok; test verisi değişmiş")


SMALL = 1024  # girdiler birkaç parçaya yayılsın; tek parça silinince yalnızca bazıları etkilensin


def test_available_only_extracts_entries_inside_available_parts(tmp_path):
    last, plan, items = prepare(tmp_path, part_size=SMALL)
    parts, spanning = drop_part_under_spanning_entry(plan, last)
    assert (last.parent / plan.layout.name(parts[0])).exists()  # başladığı parça elde, yine de atlanmalı
    out = tmp_path / "out"

    with cz.SplitReader(plan.layout, last.parent, last) as reader:
        avail = cz.select_available(plan, reader)
        result = cz.extract(plan, reader, out, available_only=True)

    removed = parts[-1]
    expected = sorted(rel for rel in EXPECTED_FILES
                      if removed not in plan.layout.parts_for(*next((s.entry.offset, s.entry.end)
                                                                    for s in plan.selected if s.rel == rel)))
    assert spanning.rel not in expected and expected
    assert files_under(out) == expected
    assert result.written == len(expected) and result.unavailable == len(EXPECTED_FILES) - len(expected)
    assert spanning in avail.unavailable
    assert avail.missing_parts == [removed]
    assert removed not in avail.used_parts and set(avail.used_parts) >= set(plan.cd_parts)
    by_name = {it.name: it.data for it in items}
    for rel in expected:
        assert (out / rel).read_bytes() == by_name[f"{ROOT}/{rel}"]


def test_without_flag_missing_part_still_stops(tmp_path):
    last, plan, _ = prepare(tmp_path, part_size=SMALL)
    parts, _ = drop_part_under_spanning_entry(plan, last)
    with pytest.raises(cz.ZipPlanError, match=f"{plan.layout.name(parts[-1])} eksik"):
        run_extract(plan, last, tmp_path / "out")


def test_available_only_all_parts_present_is_same_as_normal(tmp_path):
    last, plan, _ = prepare(tmp_path)
    with cz.SplitReader(plan.layout, last.parent, last) as reader:
        result = cz.extract(plan, reader, tmp_path / "out", available_only=True)
    assert result == cz.ExtractResult(written=4, skipped=0, dirs=1, unavailable=0)


def test_available_only_still_blocks_unsafe_names(tmp_path):
    items = dataset_items() + [Item(f"{ROOT}/Data/test/../../kacak.txt", b"x")]
    last, plan, _ = prepare(tmp_path, items)
    with cz.SplitReader(plan.layout, last.parent, last) as reader, pytest.raises(cz.ZipPlanError, match="engelleyen"):
        cz.extract(plan, reader, tmp_path / "out", available_only=True)


def test_available_only_resumes(tmp_path):
    last, plan, _ = prepare(tmp_path, part_size=SMALL)
    drop_part_under_spanning_entry(plan, last)
    out = tmp_path / "out"
    with cz.SplitReader(plan.layout, last.parent, last) as reader:
        first = cz.extract(plan, reader, out, available_only=True)
        again = cz.extract(plan, reader, out, available_only=True)
    assert again.written == 0 and again.skipped == first.written and again.unavailable == first.unavailable


def test_cli_available_only_output(tmp_path, capsys):
    last, plan, _ = prepare(tmp_path, part_size=SMALL)
    parts, _ = drop_part_under_spanning_entry(plan, last)
    out = tmp_path / "out"
    args = ["extract", "--last", str(last), "--out", str(out), "--available-only"]
    assert cz.main(args) == 0
    text = capsys.readouterr().out
    n_images = sum(1 for rel in files_under(out) if rel.endswith(".png"))
    assert f"{n_images} görüntü" in text and "atlanıyor" in text
    assert "Kullanılan parçalar" in text
    assert f"elde olmayan parçalar (1): {parts[-1]}" in text
    assert ("UYARI" in text) == ("metas/intra_test/test_label.json" not in files_under(out))
    assert "atlanan" in text


def test_available_only_warns_when_label_file_skipped():
    label = cz.Selected(cz.Entry("CelebA_Spoof/metas/intra_test/test_label.json", b"", 0, 8, 0, 1, 1, 0, 20, 0),
                        "metas/intra_test/test_label.json")
    text = cz.format_availability(cz.Availability([], [label], [74], [3]))
    assert "UYARI" in text and "test_label.json" in text