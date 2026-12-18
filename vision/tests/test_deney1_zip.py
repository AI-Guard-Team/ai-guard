"""D6: bölünmüş CelebA-Spoof zip'inden yalnızca test kısmı (celeba_zip). Sentetik arşivler, gerçek veri yok."""

import io
import random
import zipfile

import pytest
from zip_helpers import CD_KEY, Item, build_zip, expected_parts, split

from deney1 import celeba_zip as cz

ROOT = "CelebA_Spoof"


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
        item("metas/intra_test/test_label.json", b'{"Data/test/10/live/a.png": []}'),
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
