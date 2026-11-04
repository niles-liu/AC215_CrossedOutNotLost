import hashlib
import json
import tempfile

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("pdf_strikethrough")

import pdf_strikethrough as st  # noqa: E402
import pymupdf  # noqa: E402

from src.pipeline.common import StageError, pixels_sha256, read_jsonl  # noqa: E402
from src.pipeline.printed import __main__ as printed  # noqa: E402


def test_a_tiny_build(printed_out, tiny_g0):
    rows = read_jsonl(printed_out / "crops.jsonl")
    assert {r["label"] for r in rows} == {"struck", "clean"}
    for r in rows:
        assert (r["label"] == "struck") == any(s[0] == "E" for s in r["strata"])
        assert [s for s in (r["strike_type"], r["style"]) if s] == [
            s for s in r["strata"] if s[0] in "ES"
        ]
        pixels = np.asarray(Image.open(printed_out / r["crop"]))
        assert pixels_sha256(pixels) == r["pixels_sha256"]

    manifest = json.loads((printed_out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["params"]["seed"] == printed.SEED == 20261104
    assert manifest["generator"] == {
        "commit": printed.GENERATOR_COMMIT,
        "sha256": printed.GENERATOR_SHA256,
    }
    assert manifest["counts"]["struck"] + manifest["counts"]["clean"] == len(rows)

    # Each crop scores as the package scores that word, from G0's box, on the page G0 drew.
    data, words, _, _ = tiny_g0.make_page(printed.SEED, 0)
    assert hashlib.sha256(data).hexdigest() == manifest["pages"]["p000"]
    gray = st.render_page_gray(pymupdf.open(stream=data, filetype="pdf")[0])
    page = {r["name"]: r for r in rows if r["name"].startswith("p000-")}
    assert len(page) == len(words)
    for j in range(0, len(words), 7):
        crop = np.asarray(Image.open(printed_out / page[f"p000-w{j:03d}"]["crop"]))
        got = st.score_crops([st.std_crop(crop)])[0]
        assert got == st.score_word(gray, tuple(words[j]["bbox"]))


def test_the_build_is_g0_devs_size_from_nileses_seed(tiny_g0, tmp_path, monkeypatch):
    calls = []
    build = tiny_g0.build_split

    def recorded(split, seed, out):
        calls.append((split, seed))
        return build(split, seed, out)

    monkeypatch.setattr(tiny_g0, "build_split", recorded)
    monkeypatch.setattr(printed, "load_generator", lambda: tiny_g0)
    assert printed.main(["--out", str(tmp_path / "out")]) == 0
    assert calls == [("dev", 20261104)]  # "dev" holds 40% of each of G0-test's quotas


def test_the_build_needs_no_tmp(tiny_g0, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "no-tmp"))  # a read-only container's
    monkeypatch.setattr(printed, "load_generator", lambda: tiny_g0)
    assert printed.main(["--out", str(tmp_path / "out")]) == 0


def test_masked_words_are_left_out(tiny_g0, tmp_path, monkeypatch):
    build = tiny_g0.build_split

    def masked(*args):
        pages, qa = build(*args)
        pages[0]["words"][0]["masked"] = True
        return pages, qa

    monkeypatch.setattr(tiny_g0, "build_split", masked)
    monkeypatch.setattr(printed, "load_generator", lambda: tiny_g0)
    assert printed.main(["--out", str(tmp_path / "out")]) == 0
    names = {r["name"] for r in read_jsonl(tmp_path / "out" / "crops.jsonl")}
    assert "p000-w000" not in names and "p000-w001" in names
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["dropped"] == {"masked": 1}


@pytest.mark.parametrize("present", [True, False])
def test_only_g0s_generator_at_70bc407_runs(present, tmp_path, monkeypatch, caplog):
    changed = tmp_path / "g0.py"
    if present:
        changed.write_bytes(printed.GENERATOR.read_bytes() + b"\n")
    monkeypatch.setattr(printed, "GENERATOR", changed)
    assert printed.main(["--out", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out").exists()
    assert "is not G0's generator at 70bc407" in caplog.text


@pytest.mark.parametrize("seed", [20261008, 20261009, 7])
def test_g0s_own_seeds_are_refused(seed, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(printed, "SEED", seed)
    # 7 stands in for the held-back seed, which is private
    monkeypatch.setattr(printed, "G0_HELDBACK_SHA256", hashlib.sha256(b"7").hexdigest())
    assert printed.main(["--out", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out").exists()
    assert "is one of G0's" in caplog.text


def test_the_stand_in_gives_the_generator_no_g0_seed():
    with pytest.raises(StageError):
        printed.load_generator().seed("g0_dev")
