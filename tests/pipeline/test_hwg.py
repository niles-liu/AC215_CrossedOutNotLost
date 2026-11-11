import csv
import hashlib
import http.client
import io
import json
import zipfile
from urllib.error import URLError

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("pdf_strikethrough")

from src.pipeline.common import StageError, read_jsonl  # noqa: E402
from src.pipeline.hwg import __main__ as hwg  # noqa: E402
from src.pipeline.hwg import data, draw  # noqa: E402

RULE = """seed = 7

[gobo]
train = 2
val = 2
test = 2
strata = 2

[written]
train = 1
val = 1
test = 1
"""


def _image(i, fmt="PNG", paper=250):
    rng = np.random.default_rng(i)
    a = np.full((20, 50), paper, np.uint8)
    a[5:15, 5:45] = rng.integers(0, 100, (10, 40))
    buf = io.BytesIO()
    Image.fromarray(a).convert("RGB" if fmt == "JPEG" else "L").save(buf, fmt)
    return buf.getvalue()


def make_hwg_zip(path):
    """A small HWG zip with the real one's layout and naming: 6 GoBo writers (synthetic twins, and
    in collected one clean crop byte-identical to synthetic plus a real strike for the even ones),
    a label conflict, ASAP, labels-only IAM and SOW rows, and 3 written writers with circled."""
    gt = {s: [] for s in (*data.SUBSETS, "HWG-SOW-labels")}
    files = {}
    n = [0]

    def add(subset, name, label, stype="", image=None, fmt="PNG"):
        if image is None:
            n[0] += 1
            image = _image(n[0], fmt)
        files[f"HWG-Dataset/{subset}/{name}"] = image
        gt[subset].append((name, label, stype))
        return image

    for w in range(6):
        clean = [
            add("HWG-synthetic", f"images/clean/writer_{w}/{w}-word-{k}.png", "non-struck-out")
            for k in range(2)
        ]
        for k in range(2):
            add(
                "HWG-synthetic",
                f"images/struck-out/writer_{w}/{w}-word-{k}.png",
                "struck-out",
                "crossed",
            )
        add(
            "HWG-collected",
            f"datasets/GoBo/clean/writer_{w}_{w}-word-0.png",
            "non-struck-out",
            image=clean[0],
        )
        if w % 2 == 0:
            add(
                "HWG-collected",
                f"datasets/GoBo/struck-out/{w}-domain_A-0-1.png",
                "struck-out",
                "zigzag",
            )
        if w == 4:
            add(
                "HWG-collected",
                "datasets/GoBo/struck-out/4-domain_B-9-9.png",
                "struck-out",
                "crossed",
                image=clean[1],
            )
    add("HWG-collected", "datasets/ASAP/clean/sample_001_SAS_4_1_crop.png", "non-struck-out")
    add("HWG-collected", "datasets/ASAP/struck-out/SAS_3_2_0.png", "struck-out", "crossed")
    gt["HWG-collected"].append(
        ("datasets/IAM/struck-out/r06-121-09-00.png", "struck-out", "crossed")
    )
    for w in range(3):
        add("HWG-written", f"images/clean/{w:02d}/{w:02d}_01_0_0.jpg", "non-struck-out", fmt="JPEG")
        add(
            "HWG-written",
            f"images/struck-out/{w:02d}/{w:02d}_01_2_0.jpg",
            "struck-out",
            "wavy",
            fmt="JPEG",
        )
        add(
            "HWG-written",
            f"images/struck-out/{w:02d}/{w:02d}_02_0_0.jpg",
            "struck-out",
            "circled",
            fmt="JPEG",
        )
    gt["HWG-SOW-labels"].append(("train_sow/2_clean_0.jpg", "non-struck-out", ""))

    with zipfile.ZipFile(path, "w") as zf:
        for subset, rows in gt.items():
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["image_name", "label", "strikeout_type"])
            writer.writerows(rows)
            zf.writestr(f"HWG-Dataset/{subset}/gt.csv", buf.getvalue())
        for name, image in files.items():
            zf.writestr(name, image)
    return sum(len(rows) for s, rows in gt.items() if s in data.SUBSETS)


@pytest.fixture
def hwg_zip(tmp_path, monkeypatch):
    zip_path = tmp_path / "hwg.zip"
    n_rows = make_hwg_zip(zip_path)
    monkeypatch.setattr(data, "EXPECTED_MD5", data_md5(zip_path))
    rule = tmp_path / "split_rule.toml"
    rule.write_text(RULE, encoding="utf-8")
    monkeypatch.setattr(data, "RULE", rule)
    monkeypatch.setattr(data, "SPLIT", tmp_path / "split.json")
    return zip_path, n_rows


def data_md5(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def test_writers_from_both_gobo_namings():
    assert data.writer_of("HWG-collected", "datasets/GoBo/clean/writer_12_12-x-0-1-2.png") == (
        "gobo",
        "gobo-12",
    )
    assert data.writer_of(
        "HWG-collected", "datasets/GoBo/struck-out/15-domain_A_test-0-6-3.png"
    ) == ("gobo", "gobo-15")
    assert data.writer_of(
        "HWG-synthetic", "images/struck-out/writer_9/B_9-domain_B_test-2-1-1.png"
    ) == ("synthetic", "gobo-9")
    with pytest.raises(StageError):
        data.writer_of("HWG-collected", "datasets/GoBo/struck-out/no-writer.png")


def test_draw_needs_a_seed_and_never_redraws(hwg_zip, tmp_path):
    zip_path, _ = hwg_zip
    data.RULE.write_text(RULE.replace("seed = 7", "# seed ="), encoding="utf-8")
    assert draw.main(["--zip", str(zip_path)]) == 2
    data.RULE.write_text(RULE, encoding="utf-8")
    assert draw.main(["--zip", str(zip_path)]) == 0
    assert draw.main(["--zip", str(zip_path)]) == 2


def test_draw_is_deterministic_and_stratified(hwg_zip, tmp_path):
    zip_path, _ = hwg_zip
    a = draw.run(zip_path, split_path=tmp_path / "a.json")
    b = draw.run(zip_path, split_path=tmp_path / "b.json")
    assert a == b
    writers = a["writers"]
    assert {p: len(ws) for p, ws in writers.items()} == {"train": 3, "val": 3, "test": 4}
    assert "asap" in writers["test"]
    # The even writers have real strikes and the odd none: whatever the seed, each stratum gives
    # val and test one writer (fake data, so trying seeds here is fine)
    for seed in range(20):
        data.RULE.write_text(RULE.replace("seed = 7", f"seed = {seed}"), encoding="utf-8")
        writers = draw.run(zip_path, split_path=tmp_path / f"s{seed}.json")["writers"]
        for part in ("val", "test"):
            gobo = [int(w[5:]) for w in writers[part] if w.startswith("gobo")]
            assert sorted(n % 2 for n in gobo) == [0, 1], (seed, part, gobo)


def test_stage(hwg_zip, tmp_path):
    zip_path, n_rows = hwg_zip
    split = draw.run(zip_path)
    out = tmp_path / "out"
    assert hwg.main(["--out", str(out), "--zip", str(zip_path)]) == 0

    rows = read_jsonl(out / "rows.jsonl")
    assert len(rows) == n_rows
    part_of = {w: p for p, ws in split["writers"].items() for w in ws}
    kept = {p: read_jsonl(out / p / "crops.jsonl") for p in ("train", "val")}
    for part, crops in kept.items():
        assert crops
        for c in crops:
            assert part_of[c["writer"]] == part
            assert c["strike_type"] != "circled"
            assert c["label"] in ("struck", "clean")
            pixels = np.asarray(Image.open(out / part / c["crop"]))
            assert hwg.pixels_sha256(pixels) == c["pixels_sha256"]
    digests = [c["sha256"] for crops in kept.values() for c in crops]
    assert len(digests) == len(set(digests))

    dropped = {(r["subset"], r["name"]): r["dropped"] for r in rows}
    assert (
        dropped[("HWG-collected", "datasets/GoBo/struck-out/4-domain_B-9-9.png")]
        == "label-conflict"
    )
    assert dropped[("HWG-synthetic", "images/clean/writer_4/4-word-1.png")] == "label-conflict"
    assert dropped[("HWG-collected", "datasets/GoBo/clean/writer_0_0-word-0.png")] == "duplicate"
    assert dropped[("HWG-collected", "datasets/IAM/struck-out/r06-121-09-00.png")] == "no-image"
    for r in rows:
        if r["strike_type"] == "circled":
            assert (r["dropped"] == "circled") == (r["part"] != "test")
    test_names = {f"{r['subset']}/{r['name']}" for r in rows if r["part"] == "test"}
    assert not test_names & {c["name"] for crops in kept.values() for c in crops}

    first = kept["train"][0]
    crop = np.asarray(Image.open(out / "train" / first["crop"]))
    assert crop.shape[0] == 20 + 2 * round(hwg.PAD_FRAC * 20)
    assert (crop[0] == 255).all() and (crop[:, :3] == 255).all()  # padding, and paper snapped

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["params"]["seed"] == 7
    assert manifest["data_version"].endswith(data.EXPECTED_MD5)


def test_stage_refuses_without_a_split_or_with_a_writer_it_lacks(hwg_zip, tmp_path):
    zip_path, _ = hwg_zip
    assert hwg.main(["--out", str(tmp_path / "out"), "--zip", str(zip_path)]) == 2
    split = draw.run(zip_path)
    split["writers"]["train"].remove(split["writers"]["train"][0])
    data.SPLIT.write_text(json.dumps(split), encoding="utf-8")
    assert hwg.main(["--out", str(tmp_path / "out"), "--zip", str(zip_path)]) == 2


def test_wrong_zip_is_refused(hwg_zip, tmp_path, monkeypatch):
    zip_path, _ = hwg_zip
    monkeypatch.setattr(data, "EXPECTED_MD5", "0" * 32)
    assert draw.main(["--zip", str(zip_path)]) == 2


def test_without_a_zip_the_stage_downloads_it(hwg_zip, tmp_path, monkeypatch, caplog):
    zip_path, _ = hwg_zip
    draw.run(zip_path)
    asked = []

    def serve(body):
        def fake_urlopen(url, timeout):
            asked.append((url, timeout))
            return io.BytesIO(body)

        return fake_urlopen

    monkeypatch.setattr(hwg, "urlopen", serve(zip_path.read_bytes()))
    assert hwg.main(["--out", str(tmp_path / "out")]) == 0
    assert asked == [(data.ZENODO_URL, hwg.TIMEOUT)]  # a stalled download fails, never hangs
    assert read_jsonl(tmp_path / "out" / "train" / "crops.jsonl")
    monkeypatch.setattr(hwg, "urlopen", serve(zip_path.read_bytes()[:1000]))  # cut short
    assert hwg.main(["--out", str(tmp_path / "short")]) == 2
    assert "zip md5 is" in caplog.text and not (tmp_path / "short").exists()


class _Failing(io.BytesIO):
    def __init__(self, error):
        super().__init__(b"")
        self.error = error

    def read(self, *args):
        raise self.error


@pytest.mark.parametrize(
    "fails",
    [
        URLError("no route to host"),  # refused before any byte
        _Failing(TimeoutError("timed out")),  # stalled mid-download
        _Failing(http.client.IncompleteRead(b"")),  # a chunked body cut short
    ],
)
def test_a_failed_download_is_refused_with_its_reason(
    fails, hwg_zip, tmp_path, monkeypatch, caplog
):
    zip_path, _ = hwg_zip
    draw.run(zip_path)

    def fake_urlopen(url, timeout):
        if isinstance(fails, Exception):
            raise fails
        return fails

    monkeypatch.setattr(hwg, "urlopen", fake_urlopen)
    assert hwg.main(["--out", str(tmp_path / "out")]) == 2
    assert "downloading the zip from Zenodo failed" in caplog.text
    assert not (tmp_path / "out").exists()
