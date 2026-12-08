import dataclasses
import importlib.util
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import types
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

if importlib.util.find_spec("torch") is None:
    pytest.skip(
        "needs torch: uv run --project src/pipeline/train pytest tests/pipeline/test_train.py",
        allow_module_level=True,
    )

import onnx  # noqa: E402
import onnxruntime as ort  # noqa: E402
import torch  # noqa: E402
import wandb  # noqa: E402
from pdf_strikethrough import calibration, cnn, std_crop  # noqa: E402

from src.pipeline.common import pixels_digest, read_jsonl, sha256_file, write_jsonl  # noqa: E402
from src.pipeline.printed import __main__ as printed_stage  # noqa: E402
from src.pipeline.train import __main__ as train  # noqa: E402
from src.pipeline.train import data, draw, inputs, metrics, model, simulate, tune  # noqa: E402
from src.pipeline.train import recipe as R  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SHIPPED_ONNX = inputs.SHIPPED / "strike_verdict_cnn.onnx"
SHIPPED_META = json.loads((inputs.SHIPPED / "strike_verdict_cnn.meta.json").read_text("utf-8"))
# A small recipe, every knob named, so a test means the same whatever train's defaults are
SMALL = (
    *("--batch", "8", "--print-per-batch", "2"),
    *("--real", "uniform", "--no-augment", "--no-reink"),
)
TINY = ("--steps", "3", *SMALL)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("WANDB_MODE", "disabled")
    monkeypatch.setenv("GIT_COMMIT", "abc123")
    yield
    cnn.set_model_dir(None)


@pytest.fixture
def held(hwg_out, monkeypatch, tmp_path):
    """The fake split and a held-out draw for it: written-00 and gobo-3 calibrate, gobo-2 fits.
    Their one real strike gives the reported conformal thresholds one only at alpha 0.5."""
    _, split = hwg_out
    monkeypatch.setattr(inputs, "SPLIT", split)
    monkeypatch.setattr(inputs, "SPLIT_SHA256", sha256_file(split))
    writers = {"calibration": ["gobo-3", "written-00"], "folds": [["gobo-2"], [], []]}
    path = tmp_path / "heldout.json"
    path.write_text(json.dumps({"split_sha256": sha256_file(split), "writers": writers}))
    monkeypatch.setattr(inputs, "HELDOUT", path)
    monkeypatch.setattr(inputs, "HELDOUT_SHA256", sha256_file(path))
    monkeypatch.setattr(metrics, "ALPHA", 0.5)
    return writers


@pytest.fixture
def stage(hwg_out, printed_out, printtrain_out, held, tmp_path):
    """The stage on hwg's fake output and the tiny G0 builds: (exit code, --out)."""

    def go(*flags, in_dir=hwg_out[0], printed=printed_out, print_train=printtrain_out):
        out = tmp_path / "train"
        argv = [
            *("--in", str(in_dir), "--printed", str(printed)),
            *("--print-train", str(print_train), "--out", str(out), *flags),
        ]
        return train.main(argv), out

    return go


@pytest.fixture
def shipped_07(tmp_path, monkeypatch):
    """The shipped weights with p_hi 0.7 in their meta. The fake calibration writers' one real
    strike scores 0.752, which the stock 0.85 never calls, so there would be no recall to match."""
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    shutil.copy(SHIPPED_ONNX, shipped / "strike_verdict_cnn.onnx")
    meta = {**SHIPPED_META, "p_hi": 0.7}
    (shipped / "strike_verdict_cnn.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    for module in (inputs, train, tune):
        monkeypatch.setattr(module, "SHIPPED", shipped)
    monkeypatch.setattr(inputs, "SHIPPED_THRESHOLDS", (0.15, 0.7))
    return shipped


@pytest.fixture
def hwg_copy(hwg_out, tmp_path):
    shutil.copytree(hwg_out[0], tmp_path / "hwg")
    return tmp_path / "hwg"


def shipped_scores(x):
    sess = ort.InferenceSession(str(SHIPPED_ONNX), providers=["CPUExecutionProvider"])
    return sess.run(None, {sess.get_inputs()[0].name: x})[0]


def graph_shape(path):
    """An ONNX file's opset, its inputs and outputs with their types, its ops and weight names."""
    m = onnx.load(path)
    return (
        [(o.domain, o.version) for o in m.opset_import],
        [(v.name, str(v.type)) for v in [*m.graph.input, *m.graph.output]],
        [n.op_type for n in m.graph.node],
        sorted(t.name for t in m.graph.initializer),
    )


def test_the_loader_scores_the_shipped_file_as_onnx_runtime_does():
    x = np.random.default_rng(1).random((128, 1, 32, 160), dtype=np.float32)
    with torch.no_grad():
        got = model.load_shipped(SHIPPED_ONNX)(torch.from_numpy(x)).numpy()
    assert np.abs(got - shipped_scores(x)).max() < 1e-4


def test_an_export_scores_through_the_package_loader_as_torch_did(tmp_path, monkeypatch):
    net = model.load_shipped(SHIPPED_ONNX)
    with torch.no_grad():
        net.net[16].bias -= 15  # these crops' logits of 12-17 to near 0, where p tells nets apart
    path = model.export(net, tmp_path, {**SHIPPED_META, "version": "test"})

    assert graph_shape(path) == graph_shape(SHIPPED_ONNX)
    monkeypatch.setenv("PDF_STRIKETHROUGH_MODEL_DIR", str(tmp_path))
    cnn.set_model_dir(None)
    x = np.random.default_rng(2).random((64, 32, 160), dtype=np.float32)
    with torch.no_grad():
        want = torch.sigmoid(net(torch.from_numpy(x)[:, None])).numpy()
    got = cnn.score_crops(x)
    assert np.abs(got - want).max() < 1e-5
    shipped = 1 / (1 + np.exp(-shipped_scores(x[:, None]).astype(np.float64)))
    assert np.abs(got - shipped).max() > 0.5  # the trained net, not the shipped file
    meta = cnn.get_model_meta()
    assert meta["sha256"] == sha256_file(path)
    assert {k: meta[k] for k in SHIPPED_META} == {**SHIPPED_META, "version": "test"}


def test_the_shipped_weights_export_as_the_shipped_file_scores(tmp_path):
    path = model.export(model.load_shipped(SHIPPED_ONNX), tmp_path, SHIPPED_META)
    x = np.random.default_rng(3).random((64, 1, 32, 160), dtype=np.float32)
    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    assert np.abs(sess.run(None, {"crops": x})[0] - shipped_scores(x)).max() < 1e-5
    assert model.scores(model.load_shipped(SHIPPED_ONNX), data.pack(x[:, 0])).shape == (64,)


def test_an_export_with_large_logits_is_kept(tmp_path):
    net = model.load_shipped(SHIPPED_ONNX)
    with torch.no_grad():
        net.net[16].weight *= 8  # logits past 100, where float32 rounding passes 1e-4
        net.net[16].bias *= 8
    assert model.export(net, tmp_path, SHIPPED_META).is_file()


def test_an_export_that_keeps_batchnorm_or_drifts_is_refused(tmp_path, monkeypatch):
    real = torch.onnx.export
    net = model.load_shipped(SHIPPED_ONNX)
    monkeypatch.setattr(
        torch.onnx,
        "export",
        lambda *a, **k: real(*a, **k, training=torch.onnx.TrainingMode.TRAINING),
    )
    with pytest.raises(train.StageError, match="BatchNormalization"):
        model.export(net, tmp_path, SHIPPED_META)
    monkeypatch.setattr(torch.onnx, "export", lambda m, a, f, **k: shutil.copy(SHIPPED_ONNX, f))
    with torch.no_grad():
        net.net[16].bias += 0.5
    with pytest.raises(train.StageError, match="scores unlike"):
        model.export(net, tmp_path, SHIPPED_META)


# A fit's worth of crops: synthetic twins (struck = clean + a black line), real ones, and print
def _hwg(n=12):
    rng = np.random.default_rng(4)
    rows, crops = [], []
    for i in range(n):
        clean = np.zeros((32, 160), np.float32)
        clean[8:24, 20:140] = rng.random((16, 120)) * 0.6
        struck = clean.copy()
        struck[15:17, 10:150] = 1.0
        for label, crop in (("clean", clean), ("struck", struck)):
            rows.append(
                {
                    "source": "synthetic",
                    "label": label,
                    "writer": "gobo-1",
                    "name": f"s/{label}/w/{i}.png",
                }
            )
            crops.append(crop)
    for i in range(n):
        label = "clean" if i % 4 == 0 else "struck"
        rows.append({"source": "written", "label": label, "writer": "written-00", "name": f"w{i}"})
        crops.append(rng.random((32, 160)).astype(np.float32) * 0.5)
    rows.append({"source": "gobo", "label": "struck", "writer": "gobo-1", "name": "g0"})
    crops.append(rng.random((32, 160)).astype(np.float32) * 0.5)
    return data.pack(np.stack(crops)), rows  # std_crop's layout: ink 1, paper 0


def _print(n=40):
    rng = np.random.default_rng(5)
    rows = []
    for i in range(n):
        if i % 5 == 0:
            g = R.STRUCK_GROUPS[i % len(R.STRUCK_GROUPS)]
            style, stype = (g, "E1") if g[0] == "S" else ("", g)
            strata = [s for s in (stype, style) if s]
            rows.append({"label": "struck", "style": style, "strike_type": stype, "strata": strata})
        else:
            strata = [["N2"], ["N2", "N2b"], ["N3"], []][i % 4]
            rows.append({"label": "clean", "style": "", "strike_type": "", "strata": strata})
        rows[-1]["name"] = f"p{i // 4:03d}-w{i:03d}"
        rows[-1]["pixels_sha256"] = f"{i:064x}"
    return data.pack(rng.random((n, 32, 160)).astype(np.float32)), rows


def test_batchnorm_stays_the_identity_while_the_rest_trains():
    net = model.load_shipped(SHIPPED_ONNX)
    before = {k: v.clone() for k, v in net.state_dict().items()}
    recipe = R.Recipe(steps=2, lr=1e-2, batch=8, printed=2, real=2, augment=True, reink=True)
    model.fit(net, _hwg(), _print(), recipe)
    after = net.state_dict()
    batchnorm = [k for k in before if k.split(".")[1] in ("1", "5", "9")]
    assert len(batchnorm) == 15
    assert all(torch.equal(before[k], after[k]) for k in batchnorm)
    assert all(not torch.equal(before[k], after[k]) for k in before if k not in batchnorm)


def test_the_same_recipe_fits_the_same_weights():
    def fitted(**knobs):
        net = model.load_shipped(SHIPPED_ONNX)
        model.fit(net, _hwg(), _print(), R.Recipe(steps=3, batch=8, printed=2, **knobs))
        return net.state_dict()

    a, b = fitted(real=2, augment=True), fitted(real=2, augment=True)
    assert all(torch.equal(a[k], b[k]) for k in a)
    c = fitted(real=2, augment=True, seed=1)
    assert not all(torch.equal(a[k], c[k]) for k in a)


def test_inside_fit_reinking_never_shifts_hwgs_draws(monkeypatch):
    drawn = []
    real_draws = model.hwg_draws

    def spy(*args):
        draw = real_draws(*args)

        def recorded():
            got = draw()
            drawn[-1].append(got.copy())
            return got

        return recorded

    monkeypatch.setattr(model, "hwg_draws", spy)
    for reink in (False, True):
        drawn.append([])
        # 12 steps: each stream runs out and redraws its order after reinking has drawn
        recipe = R.Recipe(steps=12, batch=8, printed=2, real=2, reink=reink, augment=True)
        model.fit(model.load_shipped(SHIPPED_ONNX), _hwg(), _print(), recipe)
    assert all(np.array_equal(a, b) for a, b in zip(*drawn)) and len(drawn[0]) == 12


def test_fit_follows_the_cosine_step_by_step():
    lrs = []
    recipe = R.Recipe(steps=5, batch=8, printed=2, real=None, augment=False, reink=False)
    model.fit(
        model.load_shipped(SHIPPED_ONNX),
        _hwg(),
        _print(),
        recipe,
        log=lambda s, lr, l: lrs.append(lr),
    )
    assert lrs == [R.lr_at(recipe, s) for s in range(5)]


def test_packed_crops_unpack_to_std_crops_bit_for_bit():
    rng = np.random.default_rng(5)
    for h, w, paper in ((20, 50, 255), (40, 400, 255), (33, 12, 255), (30, 160, 200)):
        raw = np.where(rng.random((h, w)) < 0.2, rng.integers(0, 90, (h, w)), paper)
        std = std_crop(raw.astype(np.uint8))
        assert np.array_equal(data.unpack(data.pack(std)), std)


# The recipe's parts


def test_a_stream_gives_each_crop_once_a_pass():
    s = R.Stream(np.arange(10), np.random.default_rng(0))
    a, b = s.take(10), s.take(10)
    assert sorted(a) == sorted(b) == list(range(10)) and not np.array_equal(a, b)
    assert len(s.take(25)) == 25 and len(s.take(0)) == 0
    with pytest.raises(ValueError):
        s.take(-1)


def test_a_mix_keeps_its_shares_to_within_a_crop():
    rng = np.random.default_rng(0)
    parts = [(R.Stream(np.arange(0, 3), rng), 1.0), (R.Stream(np.arange(100, 400), rng), 11.0)]
    mix = R.Mix(parts)
    got = np.concatenate([mix.take(k) for k in (7, 1, 64, 3) * 25])
    assert abs((got < 100).sum() - len(got) / 12) <= 1


def test_the_hwg_draws_take_real_crops_and_written_clean_at_their_counts():
    source = np.array(["synthetic"] * 100 + ["written"] * 20 + ["gobo"] * 5)
    y = np.array([1, 0] * 50 + [1] * 18 + [0] * 2 + [1] * 5, dtype=np.float32)
    recipe = R.Recipe(real=12, printed=16, written_clean=0.25)
    draw = R.hwg_draws(recipe, source, y, np.random.default_rng(0))
    got = [draw() for _ in range(100)]
    assert {len(g) for g in got} == {48}
    flat = np.concatenate(got)
    real = source[flat] != "synthetic"
    assert real.sum() == 1200
    assert ((source[flat] == "written") & (y[flat] == 0)).sum() == 300
    uniform = R.hwg_draws(R.Recipe(real=None, printed=16), source, y, np.random.default_rng(0))
    assert sorted(np.concatenate([uniform() for _ in range(125)])) == sorted(list(range(125)) * 48)


def test_the_print_draws_stratify_within_each_class():
    _, rows = _print(200)
    draw = R.print_draws(R.Recipe(printed=16), rows, np.random.default_rng(0))
    got = np.concatenate([draw() for _ in range(200)])
    struck = np.array([rows[i]["label"] == "struck" for i in got])
    assert abs(struck.mean() - 0.2) < 0.01  # the build's own balance
    groups = [rows[i]["style"] or rows[i]["strike_type"] for i in got[struck]]
    counts = [groups.count(g) for g in R.STRUCK_GROUPS]
    assert max(counts) - min(counts) <= 1
    decoy = [any(s in R.DECOYS for s in rows[i]["strata"]) for i in got[~struck]]
    assert abs(sum(decoy) - len(decoy) / 2) <= 1


def test_the_learning_rate_falls_along_a_cosine_to_0():
    recipe = R.Recipe(steps=100, lr=1e-4)
    assert R.lr_at(recipe, 0) == 1e-4
    assert R.lr_at(recipe, 50) == pytest.approx(5e-5)
    assert R.lr_at(recipe, 100) == pytest.approx(0)


def test_augmentation_keeps_a_thin_strike_and_an_underlines_gap():
    x = torch.zeros(256, 1, 32, 160)
    x[:, :, 15, 10:150] = 1.0  # a strike one pixel thick
    got = R.augment(x, torch.Generator().manual_seed(0))
    assert got.amax(dim=(1, 2, 3)).min() > 0.3
    u = torch.zeros(256, 1, 32, 160)
    u[:, :, 10:20, 20:140] = 0.8  # letters, one empty row, an underline
    u[:, :, 21, 20:140] = 0.8
    rows = R.augment(u, torch.Generator().manual_seed(1)).mean(dim=3)[:, 0]  # (256, 32)
    for r in rows:
        line = max(i for i in range(32) if r[i] > 0.5 * r.max())  # the underline, lowest
        assert r[line - 1] < min(r[line], r[line - 2])  # its gap stays lighter than either side
    flat = R.augment(torch.full((256, 1, 32, 160), 0.5), torch.Generator().manual_seed(3))
    middle = flat[:, 0, 4:28, 4:156].median(dim=2).values.median(dim=1).values
    assert middle.min() > 0.5**1.25 - 0.05 and middle.max() < 0.5**0.8 + 0.05
    a = R.augment(u[:4], torch.Generator().manual_seed(2))
    assert torch.equal(a, R.augment(u[:4], torch.Generator().manual_seed(2)))


def test_reinking_lays_a_strike_at_its_words_ink():
    hx, rows = _hwg(6)
    x = data.unpack(hx)
    twin = model.twins(rows)
    struck = [
        i for i, r in enumerate(rows) if r["source"] == "synthetic" and r["label"] == "struck"
    ]
    assert all(rows[twin[i]]["label"] == "clean" for i in struck)
    assert twin[[i for i, r in enumerate(rows) if r["source"] == "written"]].max() == -1
    s, c = x[struck], x[twin[struck]]
    got = R.reink(s, c, np.random.default_rng(0))
    assert (got >= c - 1e-6).all()  # ink only added, as the strike was
    off = s <= c + 0.02
    assert np.array_equal(got[off], c[off])  # nothing off the stroke changes
    line = got[:, 15:17, 10:20]  # the strike where it crosses paper alone
    assert line.max() <= 0.6 * 1.25 + 1e-6 and line.mean() < 0.75
    dark = np.zeros((4, 32, 160), np.float32)
    dark[:, 8:24, 20:140] = 0.9  # a word darker than its strike
    faint = dark.copy()
    faint[:, 15:17, 10:20] = 0.5
    again = R.reink(faint, dark, np.random.default_rng(1))
    assert np.array_equal(again[faint <= dark + 0.02], dark[faint <= dark + 0.02])
    # a word too faint to measure leaves the strike as drawn, give or take the 0.75-1.25
    blank = np.zeros((4, 32, 160), np.float32)
    blank[:2, 8:24, 20:140] = 0.04
    drawn = blank.copy()
    drawn[:, 15:17, 10:150] = 0.99
    kept = R.reink(drawn, blank, np.random.default_rng(2))
    assert (kept[:, 15:17, 10:150] >= 0.99 * 0.75 - 1e-6).all()


def test_turning_one_knob_never_shifts_another_streams_draws():
    hx, rows = _hwg()
    source, y = np.array([r["source"] for r in rows]), data.labels(rows)
    draws = []
    for reink in (False, True):
        rng = {k: np.random.default_rng(v) for k, v in R.seeds(0).items()}
        if reink:
            rng["reink"].random(1000)  # reinking draws from its own stream
        draw = R.hwg_draws(R.Recipe(real=4, printed=2), source, y, rng["hwg"])
        draws.append(np.concatenate([draw() for _ in range(10)]))
    assert np.array_equal(*draws)


def test_a_recipe_the_crops_cant_feed_is_named():
    _, rows = _hwg()
    synthetic = [r for r in rows if r["source"] == "synthetic"]
    _, prows = _print()
    uniform = R.Recipe(real=None)
    assert R.shortfall(uniform, rows, prows) is None
    assert "no print crop" in R.shortfall(uniform, rows, [])
    assert "no synthetic" in R.shortfall(uniform, [r for r in rows if r not in synthetic], prows)
    assert "real draws need" in R.shortfall(R.Recipe(real=4), synthetic, prows)
    assert R.shortfall(R.Recipe(real=4, written_clean=None), rows, prows) is None
    live = [r for r in prows if r["label"] != "struck"]
    for recipe in (uniform, R.Recipe(real=4)):
        assert "need a live crop and a struck one" in R.shortfall(recipe, rows, live)
        assert "need a live crop and a struck one" in R.shortfall(
            recipe, rows, [r for r in prows if r not in live]
        )
        assert R.shortfall(dataclasses.replace(recipe, printed=0), rows, live) is None
    outside = [{**r, "style": "", "strike_type": "E1"} for r in prows if r not in live]
    assert "need a live crop" in R.shortfall(uniform, rows, live + outside)
    with pytest.raises(ValueError):
        R.Mix([])
    with pytest.raises(ValueError):
        R.Recipe(real=48, printed=16)  # leaves no synthetic crop


# The stage


def test_steps_0_scores_the_shipped_model_alone(stage, hwg_out, printed_out, printtrain_out):
    code, out = stage("--steps", "0")
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "metrics.json"]
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert result["models"] == {
        "shipped": {"version": "v3-corpus", "sha256": inputs.SHIPPED_SHA256}
    }
    assert result["rule"]["beats"] is None
    assert result["reported"]["rule_recipe_1"]["beats"] is None
    assert result["thresholds"]["judged"] == {"shipped": [0.15, 0.85]}

    val = read_jsonl(hwg_out[0] / "val" / "crops.jsonl")
    crops = [np.asarray(Image.open(hwg_out[0] / "val" / r["crop"])) for r in val]
    p = cnn.score_crops([std_crop(c) for c in crops])
    written = [p_ for p_, r in zip(p, val) if (r["source"], r["label"]) == ("written", "struck")]
    clause = result["rule"]["handwriting_recall"]["written"]
    assert clause == {
        "n": len(written),
        "shipped": sum(p_ >= 0.85 for p_ in written),
        "new": None,
        "change_points": None,
        "holds": None,
    }

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["git_commit"] == "abc123" and manifest["params"]["steps"] == 0
    assert manifest["inputs"]["hwg/val/crops.jsonl"] == sha256_file(hwg_out[0] / "val/crops.jsonl")
    assert manifest["inputs"]["printed/crops.jsonl"] == sha256_file(printed_out / "crops.jsonl")
    assert manifest["inputs"]["printtrain/crops.jsonl"] == sha256_file(
        printtrain_out / "crops.jsonl"
    )
    assert manifest["inputs"]["heldout.json"] == inputs.HELDOUT_SHA256
    assert manifest["crops"]["val"] == len(val)


def test_a_fitted_model_carries_its_calibrated_thresholds(stage, held, shipped_07):
    code, out = stage(*TINY, "--seed", "3")
    assert code == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    meta = json.loads((out / "strike_verdict_cnn.meta.json").read_text(encoding="utf-8"))
    assert meta["version"] == "v3-corpus+hwg-r2"
    assert meta["training"]["calibration"]["writers"] == held["calibration"]
    assert manifest["torch"]["threads"] == torch.get_num_threads() and manifest["platform"]
    assert len(manifest["loss_by_tenth"]) == 3
    new = result["models"]["new"]
    assert new["sha256"] == manifest["outputs"]["strike_verdict_cnn.onnx"] != inputs.SHIPPED_SHA256
    assert result["thresholds"]["judged"]["new"] == [meta["p_lo"], meta["p_hi"]]
    assert result["thresholds"]["judged"]["shipped"] == [0.15, 0.7]
    assert result["thresholds"]["matched"]["set_by"] == "written"  # gobo-3 has no real strike
    # written's is the only bound, so the pooled match is p_hi and its rule the judged one
    assert result["thresholds"]["matched"]["pooled"] == meta["p_hi"]
    assert result["reported"]["rule_at_pooled_match"] == result["rule"]
    assert meta["training"]["calibration"]["shipped"] == [0.15, 0.7]
    assert result["rule"]["handwriting_recall"]["written"]["new"] is not None
    # The same flags give the same model.
    assert stage(*TINY, "--seed", "3")[0] == 0
    rerun = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert rerun["outputs"] == manifest["outputs"]


def test_the_gate_passes_nothing_from_a_steps_0_run(stage, tmp_path):
    from src.pipeline.train import gate

    assert stage("--steps", "0")[0] == 0
    out = tmp_path / "gate"
    assert gate.main(["--in", str(tmp_path / "train"), "--out", str(out)]) == 0
    verdict = json.loads((out / "gate.json").read_text(encoding="utf-8"))
    assert verdict["passed"] is False and not (out / "model").exists()


def test_the_gate_judges_a_fitted_model_by_its_metrics(stage, held, shipped_07, tmp_path):
    from src.pipeline.train import gate

    code, train_out = stage(*TINY, "--seed", "3")
    assert code == 0
    out = tmp_path / "gate"
    assert gate.main(["--in", str(train_out), "--out", str(out)]) == 0
    result = json.loads((train_out / "metrics.json").read_text(encoding="utf-8"))
    verdict = json.loads((out / "gate.json").read_text(encoding="utf-8"))
    assert verdict["passed"] is (result["rule"]["beats"] is True)
    assert verdict["rule"] == result["rule"]
    assert (out / "model").exists() is verdict["passed"]


def test_the_defaults_run_end_to_end(stage, held, shipped_07):
    """The verdict run's recipe, train's defaults, through the stage but for its steps and,
    since the fake fit holds no written clean word, written's share of the real draws."""
    code, out = stage("--steps", "3", "--written-clean", "natural")
    assert code == 0
    want = {**R.Recipe().params(), "steps": 3, "written_clean": None}
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["params"] == {**want, "limit": None}
    meta = json.loads((out / "strike_verdict_cnn.meta.json").read_text(encoding="utf-8"))
    assert meta["training"]["recipe"] == want


def test_the_thresholds_match_the_shipped_models_recall_on_the_calibration_writers(
    stage, hwg_out, held, shipped_07, monkeypatch
):
    seen = {}
    real_thresholds = train.thresholds

    def spy(rows, scores, shipped):
        seen["call"] = (rows, dict(scores), shipped)
        return real_thresholds(rows, scores, shipped)

    scored = []
    real_score = train.score

    def score_spy(model_dir, x):
        p, meta = real_score(model_dir, x)
        scored.append((Path(model_dir), len(x), p))
        return p, meta

    monkeypatch.setattr(train, "thresholds", spy)
    monkeypatch.setattr(train, "score", score_spy)
    code, out = stage(*TINY)
    assert code == 0
    rows, scores, shipped = seen["call"]
    new_p, shipped_p = scores["new"], scores["shipped"]
    assert shipped == (0.15, 0.7)
    # the new model's calibration scores are the exported file's, as the package loads it from
    # the stage's work folder
    work = out.resolve().with_name(f".{out.name}.train-{os.getpid()}")
    assert any(d == work and n == len(rows) and p is new_p for d, n, p in scored)
    assert {r["writer"] for r in rows} == set(held["calibration"])
    # As the package calls: on p rounded to 3 decimals. written-00's one real strike is caught by
    # the shipped model at 0.7, so p_hi is the new model's score on it; gobo-3 has none to bound it.
    q = [round(float(v), 3) for v in new_p]
    written = [i for i, r in enumerate(rows) if (r["source"], r["label"]) == ("written", "struck")]
    assert len(written) == 1 and round(float(shipped_p[written[0]]), 3) >= 0.7
    assert not any(r["source"] == "gobo" for r in rows)
    clean = [i for i, r in enumerate(rows) if r["label"] == "clean"]
    assert all(round(float(shipped_p[i]), 3) > 0.15 for i in clean)  # none called clean: p_lo 0
    meta = json.loads((out / "strike_verdict_cnn.meta.json").read_text(encoding="utf-8"))
    assert (meta["p_lo"], meta["p_hi"]) == (0.0, q[written[0]])
    cnn.set_model_dir(str(out))
    assert np.allclose(cnn.score_crops(data.unpack(data.load(hwg_out[0] / "train", rows))), new_p)


def test_the_held_out_writers_never_reach_the_fit(stage, held, shipped_07, monkeypatch):
    fitted = {}
    real_fit = model.fit

    def spy(net, hwg, printed, recipe, **kw):
        fitted["writers"] = {r["writer"] for r in hwg[1]}
        return real_fit(net, hwg, printed, recipe, **kw)

    monkeypatch.setattr(model, "fit", spy)
    assert stage(*TINY)[0] == 0
    assert fitted["writers"] == {"gobo-2"}
    assert not fitted["writers"] & set(held["calibration"])


def test_a_writer_the_draw_never_saw_is_refused(stage, held, monkeypatch, caplog):
    path = inputs.HELDOUT
    other = json.loads(path.read_text())
    other["writers"]["folds"] = [[], [], []]  # gobo-2 nowhere
    path.write_text(json.dumps(other))
    monkeypatch.setattr(inputs, "HELDOUT_SHA256", sha256_file(path))
    code, out = stage("--steps", "0")
    assert code == 2 and not out.exists()
    assert "the held-out draw never saw: ['gobo-2']" in caplog.text


def test_another_held_out_draw_is_refused(stage, monkeypatch, caplog):
    monkeypatch.setattr(inputs, "HELDOUT_SHA256", "0" * 64)
    assert stage("--steps", "0")[0] == 2
    assert "is not the draw made with seed 20261105" in caplog.text


def test_a_limit_run_on_hwgs_fake_zip(stage, shipped_07):
    code, out = stage(*TINY, "--limit", "6")
    assert code == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert all(n <= 6 for n in manifest["crops"].values())
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert result["params"]["limit"] == 6  # a quick run's verdict says it is one


def test_limit_draws_each_input_on_its_own(stage, hwg_copy, held):
    def compared():
        code, out = stage("--steps", "0", "--limit", "3", in_dir=hwg_copy)
        assert code == 0
        # but for the calibration writers' crops, which stay whole: their strikes set p_hi
        rows = read_jsonl(hwg_copy / "train" / "crops.jsonl")
        calibration = [r for r in rows if r["writer"] in held["calibration"]]
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["crops"]["calibration"] == len(calibration) > 3
        result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
        return result["hwg_val"], result["printed"]

    before = compared()
    rows = read_jsonl(hwg_copy / "train" / "crops.jsonl")
    write_jsonl(hwg_copy / "train" / "crops.jsonl", [r for r in rows if r["writer"] != "gobo-2"])
    _rerecord(hwg_copy)  # the fit lost its crops; val and printed draw as before
    assert compared() == before


def test_a_recipe_the_inputs_cant_feed_is_refused(stage, caplog):
    # the fit holds no written clean word for a quarter of the real draws to come from
    code, out = stage(*TINY, "--real", "2", "--written-clean", "0.25")
    assert code == 2 and not out.exists()
    assert "the real draws need written's clean crops" in caplog.text


def _rerecord(stage_dir):
    """Record each output's sha256 in the stage's manifest again, as a stage that wrote the
    files as they now are would have."""
    path = stage_dir / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    outputs = manifest.get("outputs", {})
    for name in outputs:
        if (stage_dir / name).is_file():
            outputs[name] = sha256_file(stage_dir / name)
    path.write_text(json.dumps(manifest), encoding="utf-8")


@pytest.mark.parametrize("part", ["train", "val"])
def test_a_crop_by_a_g3_test_writer_is_refused(part, stage, hwg_out, hwg_copy, caplog):
    split = json.loads(hwg_out[1].read_text(encoding="utf-8"))
    rows = read_jsonl(hwg_copy / part / "crops.jsonl")
    rows[-1]["writer"] = split["writers"]["test"][0]
    write_jsonl(hwg_copy / part / "crops.jsonl", rows)
    assert stage("--steps", "0", in_dir=hwg_copy)[0] == 2  # edited after hwg wrote it
    assert "not the one its manifest records" in caplog.text
    _rerecord(hwg_copy)  # as an hwg that wrote the crop would
    # --limit draws from the rows checked, never instead of them
    code, out = stage("--steps", "0", "--limit", "1", in_dir=hwg_copy)
    assert code == 2 and not out.exists()
    assert "G3 test writer" in caplog.text


def _swap(path, i, j):
    rows = read_jsonl(path)
    rows[i]["crop"], rows[j]["crop"] = rows[j]["crop"], rows[i]["crop"]
    write_jsonl(path, rows)


def _edit(path, change):
    rows = read_jsonl(path)
    change(rows[0])
    write_jsonl(path, rows)


def _first_crop(d):
    return d / "train" / read_jsonl(d / "train/crops.jsonl")[0]["crop"]


def _broken_png():
    """A PNG whose second IDAT chunk is damaged: PIL raises SyntaxError, not OSError, on it."""
    buf = io.BytesIO()
    noise = np.random.default_rng(7).integers(0, 256, (400, 400), dtype=np.uint8)
    Image.fromarray(noise).save(buf, "PNG")
    png = buf.getvalue()
    second = png.index(b"IDAT", png.index(b"IDAT") + 4)
    return png[:second] + b"I\x00AT" + png[second + 4 :]


def _set_manifest(d, **fields):
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    (d / "manifest.json").write_text(json.dumps({**manifest, **fields}), encoding="utf-8")


@pytest.mark.parametrize(
    "corrupt, reason",
    [
        (
            lambda d, s: _edit(d / "train/crops.jsonl", lambda r: r.update(writer="gobo-99")),
            "in split.json's no part",
        ),
        (
            lambda d, s: _edit(d / "val/crops.jsonl", lambda r: r.update(writer=s["train"][0])),
            "in split.json's train part",
        ),
        (lambda d, s: _edit(d / "train/crops.jsonl", lambda r: r.pop("pixels_sha256")), "no pix"),
        (lambda d, s: _edit(d / "train/crops.jsonl", lambda r: r.update(label="x")), "neither"),
        (
            lambda d, s: _edit(d / "train/crops.jsonl", lambda r: r.update(crop="../x.png")),
            "not a file in crops/",
        ),
        (lambda d, s: (d / "val/crops.jsonl").write_text(""), "has no crops"),
        (lambda d, s: (d / "val/crops.jsonl").unlink(), "no .*val/crops.jsonl"),
        (lambda d, s: (d / "val/crops.jsonl").write_text("{not json\n"), "not JSON"),
        (lambda d, s: (d / "val/crops.jsonl").write_text("7\n"), "not a JSON object"),
        (lambda d, s: _swap(d / "train/crops.jsonl", 0, 1), "not the crop its row hashes"),
        (lambda d, s: _first_crop(d).unlink(), "No such file"),
        (lambda d, s: _first_crop(d).write_text(""), "cannot identify image"),
        (lambda d, s: _first_crop(d).write_bytes(_broken_png()), "broken PNG file"),
        (lambda d, s: (d / "manifest.json").write_text('{"stage": "printed"}'), "not a hwg"),
        (
            lambda d, s: _edit(d / "train/crops.jsonl", lambda r: r.update(label=["struck"])),
            "label of the wrong type",
        ),
        (lambda d, s: _set_manifest(d, params=None), "was not split by"),
        (lambda d, s: _set_manifest(d, params=[1]), "was not split by"),
    ],
)
def test_a_bad_hwg_output_is_refused(corrupt, reason, stage, hwg_out, hwg_copy, caplog):
    corrupt(hwg_copy, json.loads(hwg_out[1].read_text(encoding="utf-8"))["writers"])
    _rerecord(hwg_copy)  # as if hwg had written it so
    code, out = stage("--steps", "0", in_dir=hwg_copy)
    assert code == 2 and not out.exists()
    assert re.search(reason, caplog.text)


def test_a_bad_printed_output_or_another_split_is_refused(
    stage, hwg_out, printed_out, tmp_path, monkeypatch, caplog
):
    assert stage("--steps", "0", printed=hwg_out[0])[0] == 2
    assert "not a printed output" in caplog.text
    bad = tmp_path / "printed"
    shutil.copytree(printed_out, bad)
    _edit(bad / "crops.jsonl", lambda r: r.pop("strata"))
    _rerecord(bad)
    assert stage("--steps", "0", printed=bad)[0] == 2
    assert "no strata" in caplog.text
    shutil.rmtree(bad)
    shutil.copytree(printed_out, bad)
    _edit(bad / "crops.jsonl", lambda r: r.update(strata="E1"))  # would count strata E and 1
    _rerecord(bad)
    assert stage("--steps", "0", printed=bad)[0] == 2
    assert "strata of the wrong type" in caplog.text

    # A build from any seed but Niles's, G0's above all, is never compared on
    assert inputs.PRINTED_SEED == printed_stage.SEED
    other_seed = tmp_path / "other-seed"
    shutil.copytree(printed_out, other_seed)
    _set_manifest(other_seed, params={"seed": 20261008})
    assert stage("--steps", "0", printed=other_seed)[0] == 2
    assert "was not built from seed 20261104" in caplog.text

    other = tmp_path / "split.json"
    other.write_text(hwg_out[1].read_text(encoding="utf-8") + "\n", encoding="utf-8")
    monkeypatch.setattr(inputs, "SPLIT", other)
    assert stage("--steps", "0")[0] == 2
    assert "is not the split drawn with seed 8" in caplog.text  # split.json was redrawn
    monkeypatch.setattr(inputs, "SPLIT_SHA256", sha256_file(other))
    assert stage("--steps", "0")[0] == 2
    assert "was not split by" in caplog.text  # hwg's output is from another split


def test_a_bad_printtrain_output_is_refused(stage, printed_out, printtrain_out, tmp_path, caplog):
    assert stage("--steps", "0", print_train=printed_out)[0] == 2
    assert "not a printtrain output" in caplog.text
    other = tmp_path / "printtrain"
    shutil.copytree(printtrain_out, other)
    _set_manifest(other, params={"seed": 20261104})  # the check's own seed
    assert stage("--steps", "0", print_train=other)[0] == 2
    assert "was not built from seed 20261106" in caplog.text
    shutil.rmtree(other)
    shutil.copytree(printtrain_out, other)
    _set_manifest(other, excluded_pixels_sha256=pixels_digest(["0" * 64]))
    assert stage("--steps", "0", print_train=other)[0] == 2
    assert "did not leave out this printed check's crops" in caplog.text


def test_another_shipped_model_is_refused(stage, monkeypatch, caplog):
    monkeypatch.setattr(inputs, "SHIPPED_SHA256", "0" * 64)
    assert stage("--steps", "0")[0] == 2
    assert "not the model pdf-strikethrough-detect 0.14.0 ships" in caplog.text


def test_without_torch_the_stage_runs_and_only_training_is_refused(tmp_path):
    # torch unimportable in a fresh interpreter: the stage still imports, --steps 0 gets past the
    # check to its inputs, and training is refused by name
    def without_torch(steps: str) -> subprocess.CompletedProcess:
        argv = ["--in", "nowhere", "--printed", "nowhere", "--print-train", "nowhere"]
        argv += ["--out", str(tmp_path / "train"), "--steps", steps]
        code = (
            "import sys; sys.modules['torch'] = None\n"
            "from src.pipeline.train.__main__ import main\n"
            f"sys.exit(main({argv!r}))"
        )
        env = {**os.environ, "WANDB_MODE": "disabled", "GIT_COMMIT": "abc123"}
        return subprocess.run(
            [sys.executable, "-c", code], cwd=REPO, env=env, capture_output=True, text=True
        )

    trained = without_torch("1")
    assert trained.returncode == 2 and "no torch here" in trained.stderr
    alone = without_torch("0")
    assert alone.returncode == 2 and "not a hwg output" in alone.stderr
    assert "torch" not in alone.stderr


def test_a_wandb_folder_is_not_wandb(stage, monkeypatch, caplog):
    # what find_spec returns in an environment without wandb, run where W&B once wrote wandb/
    namespace = types.SimpleNamespace(origin=None)
    find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name: namespace if name == "wandb" else find_spec(name)
    )
    assert stage("--steps", "0")[0] == 2
    assert "no wandb here" in caplog.text


def test_a_mistyped_wandb_mode_is_refused(stage, monkeypatch, caplog):
    monkeypatch.setenv("WANDB_MODE", "ofline")
    wandb.teardown()  # W&B reads WANDB_* once a process, at its first run
    try:
        assert stage("--steps", "0")[0] == 2
    finally:
        wandb.teardown()
    assert "W&B would not start the run" in caplog.text


@pytest.mark.parametrize(
    "mode, link",
    [
        ("online", "https://wandb.ai/e/p/runs/x"),
        ("offline", "wandb/offline-run-x"),
        ("dryrun", "wandb/offline-run-x"),  # W&B's other name for offline
        ("disabled", None),
    ],
)
def test_the_manifest_links_the_wandb_run(mode, link, stage, monkeypatch):
    monkeypatch.setattr(train, "init_run", lambda stage, config, dir: _Run(mode, dir))
    code, out = stage("--steps", "0")
    assert code == 0
    assert json.loads((out / "manifest.json").read_text(encoding="utf-8"))["wandb"] == link


def test_a_crop_too_large_to_open_is_refused(stage, monkeypatch, caplog):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)  # every crop is past twice this
    assert stage("--steps", "0")[0] == 2
    assert "decompression bomb" in caplog.text


def test_calibration_writers_the_shipped_model_catches_nothing_of_are_refused(
    stage, caplog, monkeypatch
):
    monkeypatch.setattr(model, "fit", lambda *a, **k: pytest.fail("trained before refusing"))
    # at the stock 0.85 the shipped model calls none of the fake writers' real strikes struck
    code, out = stage(*TINY)
    assert code == 2 and not out.exists()
    assert "the calibration writers can't set p_hi: the shipped model calls none" in caplog.text


def test_a_shipped_meta_with_other_thresholds_is_refused(
    stage, hwg_out, printtrain_out, held, shipped_07, monkeypatch, caplog
):
    monkeypatch.setattr(inputs, "SHIPPED_THRESHOLDS", (0.15, 0.85))  # the meta says 0.7
    assert stage("--steps", "0")[0] == 2
    assert "the shipped model's meta has p_lo, p_hi (0.15, 0.7), not 0.14.0's" in caplog.text
    with pytest.raises(train.StageError, match="not 0.14.0's"):
        tune.load(hwg_out[0], printtrain_out)


def test_train_thresholds_use_real_strikes_by_source_and_every_clean_word():
    rows = (
        [{"source": "written", "label": "struck", "writer": "w"}] * 3
        + [{"source": "gobo", "label": "struck", "writer": "g"}] * 2
        + [{"source": "synthetic", "label": "struck", "writer": "g"}] * 2
        + [{"source": "written", "label": "clean", "writer": "w"}] * 2
        + [{"source": "synthetic", "label": "clean", "writer": "g"}] * 3
    )
    shipped = np.array([0.9, 0.9, 0.1, 0.9, 0.9, 0.9, 0.9, 0.1, 0.5, 0.1, 0.1, 0.5])
    new = np.array([0.8, 0.6, 0.7, 0.95, 0.45, 0.05, 0.05, 0.2, 0.25, 0.3, 0.35, 0.4])
    (p_lo, p_hi), how = train.thresholds(rows, {"new": new, "shipped": shipped}, (0.15, 0.85))
    # written: 2 caught, t 0.7; GoBo: 2 caught, t 0.45; synthetic strikes never count
    assert p_hi == 0.45 and how["set_by"] == "gobo"
    assert how["pooled"] == 0.6 and how["by_writer"] == {"g": 0.45, "w": 0.7}
    # 3 clean words called clean by the shipped model at 0.15, over both sources: 3rd smallest
    assert p_lo == 0.3
    # Behind run()'s own refusal before the fit: no real strike the shipped model calls struck
    with pytest.raises(train.StageError, match="the calibration writers can't set p_hi"):
        train.thresholds(rows, {"new": new, "shipped": np.minimum(shipped, 0.849)}, (0.15, 0.85))


def test_the_reported_rules_take_their_own_thresholds(stage, held, shipped_07, monkeypatch):
    calls = []
    real_rule = metrics.rule

    def rule_spy(val_rows, val, printed_rows, prn, p_hi):
        calls.append(dict(p_hi))
        return real_rule(val_rows, val, printed_rows, prn, p_hi)

    pooled = {}
    real_thresholds = train.thresholds

    def thresholds(rows, scores, shipped):
        (lo, hi), how = real_thresholds(rows, scores, shipped)
        how["pooled"] = pooled["v"] = round(hi / 2, 3)  # a pooled match unlike p_hi
        return (lo, hi), how

    monkeypatch.setattr(metrics, "rule", rule_spy)
    monkeypatch.setattr(train, "thresholds", thresholds)
    code, out = stage(*TINY)
    assert code == 0
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    meta = json.loads((out / "strike_verdict_cnn.meta.json").read_text(encoding="utf-8"))
    conformal = result["thresholds"]["conformal"]  # alpha 0.5: the one real strike's own score
    assert conformal["new"][1] == meta["p_hi"] and conformal["shipped"][1] != 0.7
    assert len(calls) == 3
    for at in (
        {"shipped": 0.7, "new": meta["p_hi"]},  # judged
        {"shipped": 0.7, "new": pooled["v"]},  # the pooled match
        {"shipped": conformal["shipped"][1], "new": conformal["new"][1]},  # both conformal
    ):
        assert at in calls


def test_too_few_strikes_for_the_conformal_report_leave_it_out(stage, monkeypatch):
    monkeypatch.setattr(metrics, "ALPHA", 0.05)  # needs 19 real strikes; the fake holds 1
    code, out = stage("--steps", "0")
    assert code == 0
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert result["thresholds"]["conformal"] == {"shipped": None}
    assert result["reported"]["rule_both_conformal"] is None


class _Run:
    """A W&B run that keeps nothing, with what the stage reads of a real one."""

    def __init__(self, mode: str = "online", dir: str | Path = ".") -> None:
        offline = Path(dir) / "wandb" / "offline-run-x"
        self.settings = types.SimpleNamespace(mode=mode, sync_dir=str(offline))
        self.url = "https://wandb.ai/e/p/runs/x" if mode == "online" else None
        self.summary: dict[str, object] = {}

    def log(self, *args, **kwargs):
        pass

    def finish(self, *args, **kwargs):
        pass


class _DeadRun(_Run):
    """A W&B run whose service died after it started: every call raises, as wandb's then do."""

    def log(self, *args, **kwargs):
        raise ConnectionResetError("Connection lost")

    finish = log


def _no_run(*args, **kwargs):
    raise wandb.errors.UsageError("api_key not configured")


@pytest.mark.parametrize(
    "init, steps, reason",
    [
        (_no_run, "0", "would not start"),
        (lambda *a, **k: _DeadRun(), "3", "stopped during the run"),  # in the loss log
        (lambda *a, **k: _DeadRun(), "0", "stopped during the run"),  # at finish
    ],
)
def test_a_wandb_failure_is_refused(init, steps, reason, stage, shipped_07, monkeypatch, caplog):
    monkeypatch.setattr(train, "init_run", init)  # shipped_07: so a fit gets as far as its log
    code, out = stage("--steps", steps, *SMALL)
    assert code == 2 and not out.exists()
    assert reason in caplog.text


@pytest.mark.parametrize(
    "flags",
    [
        ["--steps", "-1"],
        ["--lr", "0"],
        ["--lr", "inf"],
        ["--batch", "1"],
        ["--limit", "0"],
        ["--seed", "-1"],
        ["--seed", str(2**32)],
        ["--real", "0"],
        ["--real", "48"],  # with 16 print crops, no synthetic crop is left in a batch of 64
        ["--written-clean", "1"],
        ["--print-per-batch", "64"],
    ],
)
def test_bad_flags_exit_2(flags, stage):
    with pytest.raises(SystemExit) as e:
        stage(*flags)
    assert e.value.code == 2


# metrics.json


def _rows(source, label, n, strata=()):
    return [{"source": source, "label": label, "writer": f"{source}-0", "strata": list(strata)}] * n


def _scores(called):
    """p 1 for the first k of each run of n rows, 0 for the rest."""
    return np.array([p for n, k in called for p in [1.0] * k + [0.0] * (n - k)])


VAL_ROWS = [
    *_rows("written", "struck", 100),
    *_rows("gobo", "struck", 33),
    *_rows("written", "clean", 48),
    *_rows("synthetic", "clean", 200),
]
PRINTED_ROWS = [
    *_rows("printed", "struck", 100),
    *_rows("printed", "clean", 100),
    *_rows("printed", "clean", 50, ["N2"]),
]
AT = {"shipped": 0.85, "new": 0.5}


def test_recipe_2s_rule_counts_exactly_at_its_bounds():
    val = {
        "shipped": _scores([(100, 90), (33, 23), (48, 25), (200, 80)]),
        # 3 written strikes (3% of 100) and 2 GoBo ones fewer; fewer clean words in both sources
        "new": _scores([(100, 87), (33, 21), (48, 24), (200, 79)]),
    }
    # print: 1 point less recall, 1 more live word in 100+50, 1 more decoy in 50 (2 points)
    prn = {
        "shipped": _scores([(100, 50), (100, 0), (50, 0)]),
        "new": _scores([(100, 49), (100, 0), (50, 1)]),
    }
    rule = metrics.rule(VAL_ROWS, val, PRINTED_ROWS, prn, AT)
    assert rule["handwriting_recall"]["written"] == {
        "n": 100,
        "shipped": 90,
        "new": 87,
        "change_points": -3.0,
        "holds": True,
    }
    assert rule["handwriting_recall"]["gobo"]["holds"]  # at least 2 strikes' slack
    assert rule["handwriting_false_struck"]["holds"]
    assert rule["print_recall"]["holds"]
    assert (
        rule["print_false_struck"]["pooled"]["holds"]
        and rule["print_false_struck"]["decoys"]["holds"]
    )
    assert rule["beats"] is True

    def beats(**change):
        v = {**val, "new": _scores(change.get("val", [(100, 87), (33, 21), (48, 24), (200, 79)]))}
        p = {**prn, "new": _scores(change.get("prn", [(100, 49), (100, 0), (50, 1)]))}
        return metrics.rule(VAL_ROWS, v, PRINTED_ROWS, p, AT)

    assert (
        beats(val=[(100, 86), (33, 21), (48, 24), (200, 79)])["handwriting_recall"]["holds"]
        is False
    )
    assert (
        beats(val=[(100, 87), (33, 20), (48, 24), (200, 79)])["handwriting_recall"]["holds"]
        is False
    )
    # equal in one source and fewer in the other holds; equal in both does not
    assert beats(val=[(100, 87), (33, 21), (48, 25), (200, 79)])["handwriting_false_struck"][
        "holds"
    ]
    assert (
        beats(val=[(100, 87), (33, 21), (48, 25), (200, 80)])["handwriting_false_struck"]["holds"]
        is False
    )
    assert (
        beats(val=[(100, 87), (33, 21), (48, 26), (200, 70)])["handwriting_false_struck"]["holds"]
        is False
    )
    assert beats(prn=[(100, 48), (100, 0), (50, 1)])["print_recall"]["holds"] is False
    assert beats(prn=[(100, 49), (100, 1), (50, 1)])["print_false_struck"]["holds"] is False
    assert (
        beats(prn=[(100, 49), (100, 0), (50, 2)])["print_false_struck"]["decoys"]["holds"] is False
    )
    # Print getting better holds, however much
    assert beats(prn=[(100, 60), (100, 0), (50, 0)])["beats"] is True

    rows = [*PRINTED_ROWS[:200], *_rows("printed", "clean", 100, ["N3"])]  # 100 decoys
    shipped = _scores([(100, 50), (100, 0), (100, 0)])
    for k, holds in ((2, True), (3, False)):  # 2 points of 100 decoys, then 3
        p = {"shipped": shipped, "new": _scores([(100, 50), (100, 0), (100, k)])}
        clause = metrics.rule(VAL_ROWS, val, rows, p, AT)["print_false_struck"]["decoys"]
        assert clause["holds"] is holds


def test_each_model_is_judged_at_its_own_threshold():
    val = {"shipped": np.full(len(VAL_ROWS), 0.7), "new": np.full(len(VAL_ROWS), 0.7)}
    prn = {"shipped": np.full(len(PRINTED_ROWS), 0.7), "new": np.full(len(PRINTED_ROWS), 0.7)}
    rule = metrics.rule(VAL_ROWS, val, PRINTED_ROWS, prn, AT)
    assert rule["handwriting_recall"]["written"]["shipped"] == 0  # 0.7 < 0.85
    assert rule["handwriting_recall"]["written"]["new"] == 100  # 0.7 >= 0.5


def test_recipe_1s_rule_is_reported_at_085_for_both():
    val = {
        "shipped": _scores([(100, 90), (33, 23), (48, 0), (200, 0)]),
        "new": _scores([(100, 91), (33, 24), (48, 0), (200, 1)]),
    }
    prn = {
        "shipped": _scores([(100, 50), (100, 0), (50, 0)]),
        "new": _scores([(100, 49), (100, 1), (50, 0)]),
    }
    rule = metrics.rule_recipe_1(VAL_ROWS, val, PRINTED_ROWS, prn)
    assert rule["handwriting_false_struck"]["synthetic"]["holds"]  # exactly 0.5 points of 200
    assert rule["print_recall"]["holds"] and rule["print_false_struck"]["holds"]  # 1 point
    assert rule["beats"] is True
    no_written = VAL_ROWS[100:], {k: v[100:] for k, v in val.items()}
    assert (
        metrics.rule_recipe_1(*no_written, PRINTED_ROWS, prn)["handwriting_recall"]["holds"] is None
    )


def test_the_conformal_report_is_the_packages_rule_on_the_called_scale():
    rng = np.random.default_rng(8)
    struck, clean = rng.random(232), rng.random(5000) * 0.6
    q = lambda a: np.array([round(float(v), 3) for v in a])  # noqa: E731
    p_lo, p_hi = metrics.conformal(struck, clean)
    assert p_hi == calibration.conformal_threshold(q(struck), alpha=0.05) == np.sort(q(struck))[10]
    assert p_lo == min(float(np.quantile(q(clean), 0.95)), p_hi)
    assert metrics.conformal(struck, clean + 0.5)[0] == p_hi  # p_lo never above p_hi
    assert metrics.conformal(struck[:18], clean) is None  # 19 needed at alpha 0.05
    assert metrics.conformal(struck, clean[:0]) is None


def test_calls_are_made_on_p_rounded_to_3_decimals_as_the_package_does():
    p = np.array([0.84951, 0.8494, 0.3, 0.29951])
    assert metrics.as_called(p).tolist() == [0.85, 0.849, 0.3, 0.3]
    got = metrics.group({"shipped": p}, np.ones(4, bool), {"shipped": (0.3, 0.85)})
    assert got["at_p_hi"]["shipped"] == 0.25 and got["between"]["shipped"] == 0.25


def test_the_rule_calls_on_p_rounded_as_the_package_does():
    val_rows = [
        {"source": "written", "label": "clean"},
        {"source": "synthetic", "label": "clean"},
        {"source": "written", "label": "struck"},
        {"source": "gobo", "label": "struck"},
    ]
    edge = 0.84951  # called struck at 0.85: the package compares round(p, 3)
    val = {"shipped": np.array([edge, 0.1, edge, 0.9]), "new": np.array([0.1, 0.1, 0.9, 0.9])}
    printed_rows = [
        {"label": "struck", "strata": ["E1"]},
        {"label": "clean", "strata": []},
        {"label": "clean", "strata": ["N2"]},
    ]
    prn = {"shipped": np.array([edge, edge, 0.1]), "new": np.array([0.9, 0.1, 0.1])}
    got = metrics.rule(val_rows, val, printed_rows, prn, {"shipped": 0.85, "new": 0.5})
    assert got["handwriting_false_struck"]["written"]["shipped"] == 1
    assert got["handwriting_recall"]["written"]["shipped"] == 1
    assert got["print_recall"]["shipped"] == 1
    assert got["print_false_struck"]["pooled"]["shipped"] == 1


def test_matched_thresholds_catch_as_many_as_the_shipped_model():
    new = np.array([0.95, 0.9, 0.81234, 0.6, 0.2])
    shipped = np.array([0.9, 0.86, 0.5, 0.95, 0.1])  # three called at 0.85
    assert metrics.matched_high(new, shipped, 0.85) == 0.812  # the 3rd largest, as called
    assert (metrics.as_called(new) >= 0.812).sum() == 3
    assert metrics.matched_high(new, shipped * 0, 0.85) is None  # nothing to match
    tied = np.array([0.7, 0.7, 0.7, 0.1])
    assert metrics.matched_high(tied, np.array([0.9, 0.1, 0.1, 0.1]), 0.85) == 0.7  # all 3 called
    assert metrics.matched_low(new, shipped, 0.15) == 0.2  # the shipped model calls one clean
    at_edge = np.array([0.9, 0.86, 0.5, 0.1504, 0.1])  # 0.1504 is called as 0.15: clean too
    assert metrics.matched_low(new, at_edge, 0.15) == 0.6
    assert metrics.matched_low(new, shipped + 0.5, 0.15) == 0.0  # none: nothing called clean
    assert metrics.matched_p_lo(new, np.zeros(5), 0.15, 0.5) == 0.5  # at most p_hi


def test_matched_p_hi_takes_the_lower_source_and_skips_one_with_nothing_to_match():
    written = (np.array([0.9, 0.8, 0.7, 0.6]), np.array([0.9, 0.9, 0.1, 0.1]))  # 2 caught: 0.8
    gobo = (np.array([0.95, 0.4]), np.array([0.9, 0.9]))  # 2 caught: 0.4
    p_hi, how = metrics.matched_p_hi({"written": written, "gobo": gobo}, 0.85)
    assert p_hi == 0.4 and how["set_by"] == "gobo"
    assert how["by_source"]["written"] == {"n": 4, "shipped_calls": 2, "threshold": 0.8}
    assert how["pooled"] == 0.7  # 4 caught over both: the 4th largest of all six
    none = (gobo[0], np.array([0.1, 0.1]))
    p_hi, how = metrics.matched_p_hi({"written": written, "gobo": none}, 0.85)
    assert p_hi == 0.8 and how["by_source"]["gobo"]["threshold"] is None
    with pytest.raises(ValueError, match="no recall to match"):
        metrics.matched_p_hi({"written": (written[0], written[1] * 0), "gobo": none}, 0.85)


def test_the_breakdowns_by_source_writer_and_stratum():
    def row(source, writer, label):
        return {"source": source, "writer": writer, "label": label}

    rows = [
        row("written", "written-02", "struck"),
        row("written", "written-02", "struck"),
        row("written", "written-08", "clean"),
        row("synthetic", "gobo-1", "struck"),
        row("synthetic", "gobo-1", "clean"),
        row("gobo", "gobo-1", "struck"),
    ]
    at = {"shipped": (0.15, 0.85), "new": (0.1, 0.5)}
    scores = {
        "shipped": np.array([0.9, 0.5, 0.1, 0.95, 0.95, 0.2]),
        "new": np.array([0.6, 0.4, 0.05, 0.9, 0.3, 0.55]),
    }
    val = metrics.hwg_part(rows, scores, at)
    written = val["by_source"]["written"]
    assert written["struck"] == {
        "n": 2,
        "at_p_hi": {"shipped": 0.5, "new": 0.5},
        "between": {"shipped": 0.5, "new": 0.5},
    }
    assert written["auc"] == {"shipped": 1.0, "new": 1.0}
    assert val["by_source"]["synthetic"]["auc"]["shipped"] == 0.5  # a tie
    assert val["by_source"]["gobo"]["auc"] == {"shipped": None, "new": None}  # no clean crop
    assert set(val["by_writer"]) == {"written-02", "written-08", "gobo-1"}
    assert set(val["by_writer"]["gobo-1"]) == {"synthetic", "gobo"}  # never pooled
    assert val["by_writer"]["gobo-1"]["gobo"]["struck"]["at_p_hi"] == {"shipped": 0.0, "new": 1.0}

    rows = [
        {"label": "struck", "strata": ["E1", "S3"]},
        {"label": "clean", "strata": ["N2"]},
        {"label": "clean", "strata": []},
    ]
    printed = metrics.printed(
        rows, {"shipped": np.array([0.9, 0.9, 0.1])}, {"shipped": (0.15, 0.85)}
    )
    assert printed["pooled"]["clean"]["at_p_hi"] == {"shipped": 0.5}
    assert {s: g["n"] for s, g in printed["by_stratum"].items()} == {"E1": 1, "S3": 1, "N2": 1}
    assert printed["by_stratum"]["N2"]["at_p_hi"] == {"shipped": 1.0}


def test_auc_counts_ties_as_half():
    rng = np.random.default_rng(6)
    struck, clean = rng.integers(0, 5, 40) / 4, rng.integers(0, 5, 30) / 4
    pairs = (struck[:, None] > clean[None, :]) + 0.5 * (struck[:, None] == clean[None, :])
    assert metrics.auc(struck, clean) == round(float(pairs.mean()), 4)
    assert metrics.auc(struck, clean[:0]) is None


# The held-out writers and printtrain's folds


def test_print_folds_hold_every_font_and_keep_a_repeated_crop_together():
    rows = [{"name": f"p{p:03d}-w000", "pixels_sha256": f"{p:064x}"} for p in range(9)]
    rows.append({"name": "p007-w001", "pixels_sha256": f"{1:064x}"})  # page 1's crop, again
    folds = inputs.page_folds(rows, 3)
    assert folds[:9] == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    for f in range(3):  # page p is set in font p % 3
        assert {p % 3 for p in range(9) if folds[p] == f} == {0, 1, 2}
    assert folds[9] == folds[1] == 0  # with its first page, not page 7's fold
    assert inputs.page_folds(rows[::-1], 3)[::-1] == folds  # whatever the rows' order


# tune


def _data(n_writers=6, n_pages=9):
    """tune's inputs, made up: n_writers writers' crops in three folds, and print pages."""
    hx, hrows = [], []
    for w in range(n_writers):
        x, rows = _hwg(4)
        for r in rows:
            r["writer"] = f"{r['writer']}-{w}"
        hx.append(x)
        hrows += rows
    x = np.concatenate(hx)
    px, prows = _print(n_pages * 4)
    hfold = np.array([int(r["writer"].rsplit("-", 1)[1]) % 3 for r in hrows])
    rng = np.random.default_rng(9)
    return tune.Data(
        hx=x,
        hrows=hrows,
        hfold=hfold,
        px=px,
        prows=prows,
        pfold=np.array(inputs.page_folds(prows, 3)),
        shipped_h=rng.random(len(hrows)),
        shipped_p=rng.random(len(prows)),
        inputs={},
    )


def test_tune_cross_validates_every_crop_out_of_fold(monkeypatch):
    d = _data()
    source = np.array([r["source"] for r in d.hrows])
    real = np.array([r["label"] == "struck" for r in d.hrows]) & (source != "synthetic")
    d.shipped_h = np.where(real, 0.9, d.shipped_h)  # recall to match on every fold
    trained = []
    real_fit = model.fit

    def spy(net, hwg, printed, recipe, **kw):
        trained.append(({r["writer"] for r in hwg[1]}, {r["name"] for r in printed[1]}))
        return real_fit(net, hwg, printed, recipe, **kw)

    monkeypatch.setattr(model, "fit", spy)
    recipe = R.Recipe(steps=2, batch=8, printed=2, real=None, augment=False, reink=False)
    got = tune.cross_validate(d, recipe)
    for f, (writers, pages) in enumerate(trained):
        held_out = {r["writer"] for r, g in zip(d.hrows, d.hfold) if g == f}
        assert writers and not writers & held_out
        held_out = {r["name"] for r, g in zip(d.prows, d.pfold) if g == f}
        assert pages and not pages & held_out
    assert len(got["thresholds"]) == 3 and len(got["objective_by_fold"]) == 3
    assert set(got["guards"]) == {
        "real_recall_by_source",
        "clean_false_struck",
        "print_recall",
        "print_live",
        "print_decoys",
    }


def test_tune_refuses_a_recipe_one_folds_fit_cant_feed():
    d = _data()
    for r, f in zip(d.hrows, d.hfold):
        if r["source"] == "written" and r["label"] == "clean" and f != 0:
            r["label"] = "struck"  # written's clean words left in fold 0 alone
    with pytest.raises(train.StageError, match="on fold 0's fit: the real draws need written"):
        tune.cross_validate(d, R.Recipe(steps=2, batch=8, printed=2, real=2))


def test_tunes_objective_and_guards_count_at_their_bounds():
    d = _data()
    source = np.array([r["source"] for r in d.hrows])
    struck = np.array([r["label"] == "struck" for r in d.hrows])
    real = struck & (source != "synthetic")
    p = np.where(real, 0.9, np.where(struck, 0.5, 0.1))  # real strikes alone above the rest
    d.shipped_h = np.where(real | ~struck, 0.9, 0.0)  # every clean word called struck
    pstruck = np.array([r["label"] == "struck" for r in d.prows])
    d.shipped_p = np.where(pstruck, 0.9, 0.0)
    got = tune.judge(d, p, np.where(pstruck, 0.95, 0.0))
    assert got["objective"] == 0.0 and got["eligible"] and got["gap"] == 0
    assert got["thresholds"] == [0.9, 0.9, 0.9]
    written_clean = (source == "written") & ~struck
    p2 = np.where(written_clean, 0.95, p)  # every clean written word called struck
    assert tune.judge(d, p2, np.where(pstruck, 0.95, 0.0))["objective"] == 50.0
    worse = tune.judge(d, p, np.where(pstruck, 0.0, 0.0))  # print recall gone
    assert not worse["guards"]["print_recall"] and not worse["eligible"]
    d.shipped_h = np.where(real, 0.5, d.shipped_h)  # the shipped model catches no real strike
    with pytest.raises(train.StageError, match="fold 0 can't set a threshold: the shipped model"):
        tune.judge(d, p, np.where(pstruck, 0.95, 0.0))


def test_tune_judges_each_fold_at_its_threshold_and_the_shipped_model_at_its_p_hi():
    d = _data(n_writers=7)  # fold 0 holds three writers, folds 1 and 2 two each
    source = np.array([r["source"] for r in d.hrows])
    struck = np.array([r["label"] == "struck" for r in d.hrows])
    written, gobo = struck & (source == "written"), struck & (source == "gobo")
    written_clean, gobo_clean = (source == "written") & ~struck, (source == "synthetic") & ~struck
    p = np.zeros(len(d.hrows))
    for f, base in enumerate((0.1, 0.4, 0.7)):
        here = np.flatnonzero(written & (d.hfold == f))
        p[here] = base + 0.01 * np.arange(len(here))  # all caught by the shipped model: t is base
    p[gobo] = 0.99
    fold0 = d.hfold == 0
    p[(written_clean | gobo_clean) & fold0] = 0.2  # called struck in fold 0 alone
    p[written_clean & ~fold0] = 0.05  # above GoBo's clean words, below the threshold
    # GoBo's strikes at 0.8: above every threshold but under 0.85, so the shipped model catches
    # none of them as it ships, and GoBo sets no bound
    d.shipped_h = np.where(written, 0.9, np.where(gobo, 0.8, 0.5))
    synthetic = struck & (source == "synthetic")
    d.shipped_h[synthetic], p[synthetic] = 0.9, 0.01  # caught, but never a source
    edge = 0.84951  # called at 0.85, as the package compares round(p, 3)
    d.shipped_h[np.flatnonzero(written)[0]] = edge
    pstruck = np.array([r["label"] == "struck" for r in d.prows])
    pp = np.where(pstruck, 0.95, np.where(d.pfold == 0, 0.2, 0.0))  # live words over fold 0's
    pp[np.flatnonzero(~pstruck & (d.pfold == 0))[0]] = 0.09951  # called at fold 0's 0.1
    pp[np.flatnonzero(~pstruck & (d.pfold == 2))[0]] = 0.5  # under fold 2's 0.7, over fold 0's
    d.shipped_p = np.where(pstruck, 0.9, 0.5)
    d.shipped_p[np.flatnonzero(~pstruck)[0]] = edge
    got = tune.judge(d, p, pp)
    assert got["thresholds"] == [0.1, 0.4, 0.7]
    assert [m["set_by"] for m in got["matched"]] == ["written"] * 3
    assert all(m["by_source"]["gobo"]["threshold"] is None for m in got["matched"])
    w0, g0 = int((written_clean & fold0).sum()), int((gobo_clean & fold0).sum())
    wn, gn = int(written_clean.sum()), int(gobo_clean.sum())
    assert gn == 7 * 4  # GoBo's clean words are the synthetic set's
    assert got["clean"] == {
        "written": {"n": wn, "new": w0, "shipped": 0},
        "gobo": {"n": gn, "new": g0, "shipped": 0},
    }
    assert got["objective_counts"] == [w0, wn, g0, gn]
    assert got["objective"] == round(50 * (w0 / wn + g0 / gn), 3)  # pooled over unequal folds
    assert got["objective_by_fold"] == [100.0, 0.0, 0.0]
    live = ~pstruck
    new_live = int((live & (d.pfold == 0)).sum())
    assert got["print"]["live"] == {"n": int(live.sum()), "new": new_live, "shipped": 1}
    assert got["print"]["recall"]["shipped"] == int(pstruck.sum())
    assert got["recall"]["written"] == {"n": 21, "new": 21, "shipped": 21, "holds": True}
    assert got["recall"]["gobo"] == {"n": 7, "new": 7, "shipped": 0, "holds": True}
    assert got["written_minus_gobo_clean_logit"] > 0
    d.shipped_at = (0.15, 0.75)  # a shipped model whose meta says 0.75 catches GoBo's at 0.8
    assert tune.judge(d, p, pp)["recall"]["gobo"]["shipped"] == 7


def test_at_tunes_threshold_no_source_catches_fewer_than_the_shipped_model():
    d = _data(n_writers=9)
    source = np.array([r["source"] for r in d.hrows])
    real = np.array([r["label"] == "struck" for r in d.hrows]) & (source != "synthetic")
    pstruck = np.array([r["label"] == "struck" for r in d.prows])
    d.shipped_p = np.where(pstruck, 0.9, 0.0)
    rng = np.random.default_rng(11)
    for _ in range(25):
        p = rng.random(len(d.hrows))
        d.shipped_h = np.where(real, 0.7 + 0.3 * rng.random(len(d.hrows)), 0.0)
        got = tune.judge(d, p, np.where(pstruck, 0.95, 0.0))
        assert got["guards"]["real_recall_by_source"]
        assert all(r["new"] >= r["shipped"] for r in got["recall"].values())
        q = metrics.as_called(p)
        for f, (t, how) in enumerate(zip(got["thresholds"], got["matched"])):
            # the highest such threshold: above it the source that set it catches too few
            s = how["set_by"]
            here = real & (d.hfold == f) & (source == s)
            assert (
                (q[here] > t).sum() < how["by_source"][s]["shipped_calls"] <= (q[here] >= t).sum()
            )


def test_tunes_print_guards_hold_exactly_at_their_bounds():
    d = _data()
    # 200 struck, 700 plain live words, 100 decoys: 0.5 points is 1 struck and 4 live, 1 point 1 decoy
    struck = [{"label": "struck", "style": "S1", "strike_type": "E1", "strata": ["E1", "S1"]}] * 200
    plain = [{"label": "clean", "style": "", "strike_type": "", "strata": []}] * 700
    decoys = [{"label": "clean", "style": "", "strike_type": "", "strata": ["N2"]}] * 100
    d.prows = [
        dict(r, name=f"p{i // 50:03d}-w{i:03d}") for i, r in enumerate(struck + plain + decoys)
    ]
    d.pfold = np.array([i % 3 for i in range(1000)])
    d.shipped_p = np.array([1.0] * 200 + [0.0] * 800)
    source = np.array([r["source"] for r in d.hrows])
    real = np.array([r["label"] == "struck" for r in d.hrows]) & (source != "synthetic")
    p = np.where(real, 0.9, 0.1)
    d.shipped_h = np.where(real, 0.9, 0.0)

    def guards(missed, live, decoy):
        pp = np.array([0.0] * missed + [1.0] * (200 - missed) + [0.0] * 800)
        pp[200 : 200 + live] = 1.0  # plain live words called struck
        pp[900 : 900 + decoy] = 1.0
        return tune.judge(d, p, pp)["guards"]

    assert guards(1, 0, 0)["print_recall"] and not guards(2, 0, 0)["print_recall"]
    assert guards(0, 4, 0)["print_live"] and not guards(0, 5, 0)["print_live"]
    assert guards(0, 0, 1)["print_decoys"] and not guards(0, 0, 2)["print_decoys"]


def _counts(objective):
    """Counts whose exact objective is `objective`, to a thousandth of a point."""
    k = round(objective * 1000)
    return [k, 100_000, k, 100_000]


def _result(name, objective, by_fold, eligible=True, gap=0.0):
    """A config's result; `gap` the points it falls short of eligibility, all of them in live print
    called struck (in tenths of a point)."""
    return {
        "name": name,
        "objective": objective,
        "objective_by_fold": by_fold,
        "objective_counts": _counts(objective),
        "objective_counts_by_fold": [_counts(o) for o in by_fold],
        "eligible": eligible,
        "recall": {s: {"n": 100, "new": 100, "shipped": 100} for s in ("written", "gobo")},
        "clean": {s: {"n": 100, "new": 0, "shipped": 1} for s in ("written", "gobo")},
        "print": {
            "recall": {"n": 1000, "new": 1000, "shipped": 1000},
            "live": {"n": 1000, "new": 5 + round(10 * gap), "shipped": 0},
            "decoys": {"n": 100, "new": 0, "shipped": 0},
        },
    }


def test_a_variant_must_clearly_beat_an_eligible_incumbent():
    inc = _result("inc", 20.0, [20, 20, 20])
    assert tune.choose(inc, [_result("a", 18.5, [10, 22, 23])]) is inc  # under 2 points
    assert tune.choose(inc, [_result("b", 18.0, [10, 21, 23])]) is inc  # lower in 1 fold of 3
    assert tune.choose(inc, [_result("g", 18.5, [18.5, 18.5, 18.5])]) is inc  # every fold, <2
    good = _result("c", 18.0, [19, 19, 16])
    assert tune.choose(inc, [good]) is good
    best = _result("d", 10.0, [10, 10, 10])
    assert tune.choose(inc, [good, best, _result("e", 5.0, [5, 5, 5], eligible=False)]) is best
    tie = _result("f", 10.0, [10, 10, 10])
    assert tune.choose(inc, [best, tie]) is best  # an exact tie goes to the earlier


def test_an_ineligible_incumbent_gives_way_to_any_eligible_variant():
    inc = _result("inc", 5.0, [5, 5, 5], eligible=False)
    assert tune.choose(inc, [_result("a", 30.0, [30, 30, 30])])["name"] == "a"
    assert tune.choose(inc, [_result("b", 1.0, [1, 1, 1], eligible=False)]) is inc
    lowest = tune.choose(inc, [_result("c", 30.0, [30] * 3), _result("d", 20.0, [20] * 3)])
    assert lowest["name"] == "d"


def test_with_nothing_eligible_the_incumbent_moves_toward_eligibility():
    inc = _result("inc", 5.0, [5] * 3, eligible=False, gap=2.0)
    a = _result("a", 1.0, [1] * 3, eligible=False, gap=1.5)
    b = _result("b", 30.0, [30] * 3, eligible=False, gap=1.0)
    c = _result("c", 1.0, [1] * 3, eligible=False, gap=1.0)
    assert (
        tune.choose(inc, [a, b, c]) is b
    )  # the closest, not the lowest objective; then the earlier
    assert tune.choose(inc, [_result("d", 1.0, [1] * 3, eligible=False, gap=2.0)]) is inc
    assert tune.choose(inc, [a, _result("e", 40.0, [40] * 3)])["name"] == "e"  # eligible first


def test_the_gap_is_each_guards_excess_in_points():
    r = _result("r", 0.0, [0.0] * 3, eligible=False)
    assert tune.gap(r) == 0  # every guard exactly at its bound
    r["recall"]["written"] = {"n": 100, "new": 90, "shipped": 100}  # 7 under the slack of 3
    r["clean"] = {
        "written": {"n": 50, "new": 10, "shipped": 10},
        "gobo": {"n": 200, "new": 5, "shipped": 4},
    }  # GoBo two fewer: 1 point (written one fewer and GoBo one fewer: 2.5)
    r["print"]["recall"] = {"n": 200, "new": 198, "shipped": 200}  # 1 point lost, 0.5 allowed
    r["print"]["decoys"] = {"n": 100, "new": 3, "shipped": 0}  # 3 points added, 1 allowed
    assert tune.gap(r) == 7 + 1 + Fraction(1, 2) + 2


def test_a_source_with_no_clean_words_is_never_the_one_with_fewer():
    none = {"n": 0, "new": 0, "shipped": 0}
    assert tune._clean_excess({"written": none, "gobo": {"n": 10, "new": 5, "shipped": 5}}) == 10
    assert tune._clean_excess({"written": none, "gobo": {"n": 10, "new": 4, "shipped": 5}}) == 0
    assert tune._clean_excess({"written": none, "gobo": none}) > 0


def test_tunes_clean_guard_is_rule_v2s_clause_1():
    d = _data()
    source = np.array([r["source"] for r in d.hrows])
    struck = np.array([r["label"] == "struck" for r in d.hrows])
    real = struck & (source != "synthetic")
    written_clean, gobo_clean = (source == "written") & ~struck, (source == "synthetic") & ~struck
    pstruck = np.array([r["label"] == "struck" for r in d.prows])
    d.shipped_p = np.where(pstruck, 0.9, 0.0)
    pp = np.where(pstruck, 0.95, 0.0)

    def guard(new_written, new_gobo, shipped_written, shipped_gobo):
        """The guard with that many clean words called struck in each source by each model."""
        p = np.where(real, 0.9, 0.0)
        p[np.flatnonzero(written_clean)[:new_written]] = 0.95
        p[np.flatnonzero(gobo_clean)[:new_gobo]] = 0.95
        d.shipped_h = np.where(real, 0.9, 0.0)
        d.shipped_h[np.flatnonzero(written_clean)[:shipped_written]] = 0.9
        d.shipped_h[np.flatnonzero(gobo_clean)[:shipped_gobo]] = 0.9
        return tune.judge(d, p, pp)["guards"]["clean_false_struck"]

    assert guard(1, 2, 1, 3)  # no more in either, fewer in GoBo
    assert not guard(1, 3, 1, 3)  # no fewer in either
    assert not guard(2, 0, 1, 3)  # more in written, though fewer in GoBo


def test_adoption_is_decided_on_exact_counts():
    def result(pooled, by_fold):
        return {"objective_counts": pooled, "objective_counts_by_fold": by_fold, "eligible": True}

    w, g = 84, 20_363  # tune's real denominators: written's and GoBo's clean words
    inc = result([10, w, 0, g], [[10, w, 0, g]] * 3)
    assert not tune.replaces(result([4, w, 640, g], [[4, w, 640, g]] * 3), inc)  # 1.99995 lower
    inc = result([12, w, 385, g], [[12, w, 385, g]] * 3)
    assert tune.replaces(result([8, w, 540, g], [[8, w, 540, g]] * 3), inc)  # 2.00036 lower
    two = result([8, w, 540, g], [[8, w, 540, g], [13, w, 385, g], [8, w, 540, g]])
    assert tune.replaces(two, inc)  # lower in two folds of three
    assert tune.exact([0, 0, 1, 2]) == 25  # a share with no word counts 0


def test_the_base_is_config_0_whatever_recipes_defaults():
    want = {"steps": 1300, "lr": 1e-4, "batch": 64, "seed": 0, "real": None}
    want |= {"written_clean": 0.25, "printed": 16, "augment": False, "reink": False}
    assert tune.BASE.params() == want  # as the search at cfcf8ac ran it


def test_the_search_runs_its_stages_in_order():
    seen = []

    def evaluate(eligible_after, logit=1.0, closer=True):
        def go(name, recipe):
            seen.append((name, recipe))
            better = 30.0 - 5 * len(seen)  # each config clearly better than the last
            eligible = len(seen) >= eligible_after
            gap = 0.0 if eligible else 10.0 - len(seen) if closer else 5.0  # each closer, or not
            return {
                **_result(name, better, [better] * 3, eligible=eligible, gap=gap),
                "recipe": recipe.params(),
                # the base's the other way, so stage 5 shows whose it reads
                "written_minus_gobo_clean_logit": -logit if name == "0-base" else logit,
            }

        return go

    chosen, decisions = tune.search(evaluate(1))
    names = [n for n, _ in seen]
    assert names == [
        "0-base",
        "1-reink",
        "2-real5-augment",
        "2-real12-augment",
        "2-real24-augment",
        "2-real12",
        "3-print8",
        "4-steps2600",
        "5-written-clean-half",
    ]
    recipes = dict(seen)
    assert recipes["0-base"] == tune.BASE
    assert recipes["1-reink"] == dataclasses.replace(tune.BASE, reink=True)
    for n in (5, 12, 24):
        want = dataclasses.replace(recipes["1-reink"], real=n, written_clean=0.25, augment=True)
        assert recipes[f"2-real{n}-augment"] == want
    want = dataclasses.replace(recipes["1-reink"], real=12, written_clean=0.25, augment=False)
    assert recipes["2-real12"] == want  # the lowest of stage 2, so the incumbent from here
    assert recipes["3-print8"] == dataclasses.replace(recipes["2-real12"], printed=8)
    assert recipes["4-steps2600"] == dataclasses.replace(recipes["3-print8"], steps=2600)
    half = dataclasses.replace(recipes["4-steps2600"], written_clean=0.5)
    assert recipes["5-written-clean-half"] == half
    assert chosen["name"] == "5-written-clean-half" and decisions[-1]["incumbent"] == chosen["name"]

    seen.clear()
    tune.search(evaluate(1, logit=-1.0))
    assert [n for n, _ in seen][-1] == "5-written-clean-natural"
    assert dict(seen)["5-written-clean-natural"].written_clean is None

    seen.clear()
    chosen, _ = tune.search(evaluate(99, logit=-1.0))  # nothing eligible, each config closer
    names = [n for n, _ in seen]
    recipes = dict(seen)
    assert names[-4:] == ["3-print24", "4-steps2600", "5-written-clean-natural", "6-print32"]
    assert recipes["3-print24"] == dataclasses.replace(recipes["2-real12"], printed=24)
    assert recipes["4-steps2600"] == dataclasses.replace(recipes["3-print24"], steps=2600)
    natural = dataclasses.replace(recipes["4-steps2600"], written_clean=None)
    assert recipes["5-written-clean-natural"] == natural
    assert recipes["6-print32"] == dataclasses.replace(natural, printed=32)
    assert chosen["name"] == "6-print32"

    seen.clear()
    chosen, _ = tune.search(evaluate(99, closer=False))  # nothing eligible, none closer
    names = [n for n, _ in seen]
    recipes = dict(seen)
    assert "3-print24" in names and names[-1] == "6-print32" and chosen["name"] == "0-base"
    assert "5-written-clean-natural" not in names  # the base drew hwg uniformly all along
    assert recipes["3-print24"] == dataclasses.replace(tune.BASE, printed=24)
    assert recipes["4-steps2600"] == dataclasses.replace(tune.BASE, steps=2600)
    assert recipes["6-print32"] == dataclasses.replace(tune.BASE, printed=32)

    seen.clear()
    tune.search(evaluate(3))  # eligible from stage 2: stage 3 reads the incumbent after it
    assert "3-print8" in [n for n, _ in seen]


def test_tune_reads_no_val_and_reuses_a_finished_config(
    hwg_copy, printtrain_out, held, tmp_path, monkeypatch, caplog
):
    (hwg_copy / "val" / "crops.jsonl").unlink()  # tune never opens val/
    calls = []
    done = {k: v for k, v in _result("", 10.0, [10, 10, 10]).items() if k != "name"}
    monkeypatch.setattr(
        tune,
        "cross_validate",
        lambda d, r: calls.append(r) or {**done, "written_minus_gobo_clean_logit": 0.0},
    )
    loaded = {"hwg/train/crops.jsonl": "a"}
    monkeypatch.setattr(tune, "load", lambda i, p: dataclasses.replace(_data(), inputs=loaded))
    args = types.SimpleNamespace(
        in_dir=hwg_copy, print_train=printtrain_out, out_dir=tmp_path / "t"
    )
    first = tune.run(args)
    n = len(calls)
    assert first["chosen"]["name"] == "0-base"  # nothing clearly better
    assert tune.run(args)["configs"] == first["configs"] and len(calls) == n  # all reused
    monkeypatch.setenv("GIT_COMMIT", "def456")
    tune.run(args)
    assert len(calls) == n  # a commit that changes no code they depend on reuses them
    monkeypatch.setattr(tune, "code_sha256", lambda: "changed")
    tune.run(args)
    assert len(calls) == 2 * n  # changed code runs them again
    loaded = {"hwg/train/crops.jsonl": "b"}
    tune.run(args)
    assert len(calls) == 3 * n  # and other inputs
    monkeypatch.setattr(tune, "environment", lambda: {"threads": 1})
    tune.run(args)
    assert len(calls) == 4 * n  # and another environment
    (args.out_dir / "configs" / "0-base.json").write_text('{"key": {', encoding="utf-8")
    assert not list((args.out_dir / "configs").glob("*.tmp"))  # each written whole
    tune.run(args)
    assert len(calls) == 4 * n + 1  # a file cut short is run again, not a crash
    monkeypatch.setenv("GIT_COMMIT", "def456-dirty")
    with pytest.raises(train.StageError, match="clean checkout"):
        tune.run(args)


def test_tune_loads_only_the_fit_writers(hwg_out, printtrain_out, held, monkeypatch):
    asked = []
    real_load = data.load
    monkeypatch.setattr(data, "load", lambda d, rows: asked.append(rows) or real_load(d, rows))
    (hwg_out[0] / "val").rename(hwg_out[0] / "val-away")
    try:
        d = tune.load(hwg_out[0], printtrain_out)
    finally:
        (hwg_out[0] / "val-away").rename(hwg_out[0] / "val")
    assert {r["writer"] for r in d.hrows} == {"gobo-2"}
    assert {r["writer"] for r in asked[0]} == {"gobo-2"}  # the others' crops never read
    assert d.shipped_at == (0.15, 0.85)  # the shipped model's meta's
    assert len(d.shipped_h) == len(d.hrows) and len(d.shipped_p) == len(d.prows)


def test_tune_reads_the_shipped_thresholds_from_its_meta(hwg_out, printtrain_out, held, shipped_07):
    assert tune.load(hwg_out[0], printtrain_out).shipped_at == (0.15, 0.7)


def test_tune_refuses_print_other_than_printtrain(
    hwg_out, printed_out, printtrain_out, held, tmp_path
):
    with pytest.raises(train.StageError, match="not a printtrain output"):
        tune.load(hwg_out[0], printed_out)

    def edited(change_manifest=None, change_rows=None):
        copy = tmp_path / f"pt{len(list(tmp_path.iterdir()))}"
        shutil.copytree(printtrain_out, copy)
        rows = read_jsonl(copy / "crops.jsonl")
        if change_rows:
            change_rows(rows)
            write_jsonl(copy / "crops.jsonl", rows)
        manifest = json.loads((copy / "manifest.json").read_text(encoding="utf-8"))
        manifest["outputs"]["crops.jsonl"] = sha256_file(copy / "crops.jsonl")
        if change_manifest:
            change_manifest(manifest)
        (copy / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return copy

    with pytest.raises(train.StageError, match="records no printed check left out"):
        tune.load(hwg_out[0], edited(change_manifest=lambda m: m.pop("excluded_pixels_sha256")))
    with pytest.raises(train.StageError, match="names no page"):
        tune.load(hwg_out[0], edited(change_rows=lambda rows: rows[3].update(name="page-1")))
    with pytest.raises(train.StageError, match="no name"):
        tune.load(hwg_out[0], edited(change_rows=lambda rows: rows[3].pop("name")))


def test_tune_claims_its_out_before_loading_anything(printed_out, tmp_path, monkeypatch):
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(train.StageError, match="not a folder"):
        tune.claim(tmp_path / "file")
    (tmp_path / "busy").mkdir()
    (tmp_path / "busy" / "notes.txt").write_text("x", encoding="utf-8")
    with pytest.raises(train.StageError, match="something other than a tune output"):
        tune.claim(tmp_path / "busy")
    with pytest.raises(train.StageError, match="holds a printed output"):
        tune.claim(printed_out)
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        with pytest.raises(train.StageError, match="can't write to"):
            tune.claim(locked / "out")
    finally:
        locked.chmod(0o700)
    tune.claim(tmp_path / "fresh")
    manifest = json.loads((tmp_path / "fresh" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest == {"stage": "tune"}
    tune.claim(tmp_path / "fresh")  # its own output: a rerun resumes it
    monkeypatch.setattr(tune, "load", lambda i, p: pytest.fail("loaded before --out was checked"))
    args = types.SimpleNamespace(in_dir=tmp_path, print_train=tmp_path, out_dir=tmp_path / "busy")
    with pytest.raises(train.StageError, match="something other than a tune output"):
        tune.run(args)


def test_tunes_command_line_refuses_with_one_line(printtrain_out, tmp_path, monkeypatch, caplog):
    argv = ["--in", str(tmp_path / "nowhere"), "--print-train", str(printtrain_out)]
    argv += ["--out", str(tmp_path / "tune")]
    assert tune.main(argv) == 2 and "not a hwg output" in caplog.text
    monkeypatch.setattr(tune, "SHIPPED_SHA256", "0" * 64)
    assert tune.main(argv) == 2 and "the shipped model is not 0.14.0's" in caplog.text
    find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name: None if name == "onnx" else find_spec(name)
    )
    assert tune.main(argv) == 2 and "no onnx here" in caplog.text


def test_the_defaults_are_the_recipe_the_search_chose():
    chosen = {"steps": 2600, "lr": 1e-4, "batch": 64, "seed": 0, "real": 24}
    chosen |= {"written_clean": 0.25, "printed": 24, "augment": True, "reink": True}
    assert R.Recipe().params() == chosen  # tune.json's choice at cfcf8ac: 4-steps2600


def test_the_flags_build_the_recipe():
    paths = ["--in", "a", "--printed", "b", "--print-train", "c", "--out", "d"]
    assert train.parse_args(paths).recipe == R.Recipe()
    flags = ["--steps", "7", "--lr", "0.001", "--batch", "32", "--seed", "5", "--real", "12"]
    flags += ["--written-clean", "natural", "--print-per-batch", "8", "--no-augment", "--no-reink"]
    assert train.parse_args(paths + flags).recipe == R.Recipe(
        steps=7,
        lr=0.001,
        batch=32,
        seed=5,
        real=12,
        written_clean=None,
        printed=8,
        augment=False,
        reink=False,
    )
    assert train.parse_args([*paths, "--real", "uniform"]).recipe.real is None
    assert train.parse_args([*paths, "--real", "4", "--written-clean", "0.4"]).recipe == R.Recipe(
        real=4, written_clean=0.4
    )


def test_limits_draw_follows_the_seed(stage, monkeypatch):
    kept = []
    real_load = data.load
    monkeypatch.setattr(
        data, "load", lambda d, rows: kept.append([r["name"] for r in rows]) or real_load(d, rows)
    )
    runs = []
    for seed in ("1", "1", "2"):
        kept.clear()
        assert stage("--steps", "0", "--limit", "5", "--seed", seed)[0] == 0
        runs.append(list(kept))
    assert runs[0] == runs[1] and runs[0] != runs[2]


# simulate

# Recipe 2's written fit writers, in its folds (heldout.json at 588fd65)
WRITTEN_FOLDS = [
    ["written-03", "written-07", "written-12"],
    ["written-00", "written-01"],
    ["written-05", "written-14"],
]
WRITTEN = sorted(w for f in WRITTEN_FOLDS for w in f)
TINY_RECIPE = R.Recipe(steps=2, batch=8, printed=2, real=None, augment=False, reink=False)


def _sim_data():
    """Recipe 2's fit writers, made up: written's seven in its folds, 22 GoBo writers dealt 8/7/7,
    a few crops each. The shipped model catches every written strike and no GoBo one."""
    rng = np.random.default_rng(12)
    rows, fold = [], []
    for f, writers in enumerate(WRITTEN_FOLDS):
        for w in writers:
            for i in range(6):
                label = "clean" if i < 2 else "struck"
                rows.append({"source": "written", "label": label, "writer": w, "name": f"{w}/{i}"})
                fold.append(f)
    for g in range(22):
        w = f"gobo-{g}"
        for label in ("clean", "struck"):
            for i in range(2):
                name = f"s/{label}/{w}/{i}.png"
                rows.append({"source": "synthetic", "label": label, "writer": w, "name": name})
                fold.append(g % 3)
        for i in range(g % 4):  # real strikes, which set the strata
            rows.append({"source": "gobo", "label": "struck", "writer": w, "name": f"{w}-{i}"})
            fold.append(g % 3)
    px, prows = _print(36)
    struck = np.array([r["label"] == "struck" for r in rows])
    written = np.array([r["source"] == "written" for r in rows])
    return tune.Data(
        hx=data.pack(rng.random((len(rows), 32, 160)).astype(np.float32) * 0.6),
        hrows=rows,
        hfold=np.array(fold),
        px=px,
        prows=prows,
        pfold=np.array(inputs.page_folds(prows, 3)),
        shipped_h=np.where(struck & written, 0.9, 0.8 * rng.random(len(rows))),
        shipped_p=rng.random(len(prows)),
        inputs={},
    )


@pytest.fixture
def simulated(tmp_path, monkeypatch):
    """simulate on _sim_data with the tiny recipe and 3 GoBo draws, recipe 2's draw a file of its
    own, and a tune output whose 4-steps2600 is the tiny recipe's k = 2, r = 0: (data, the tune
    output, simulate's argv)."""
    d = _sim_data()
    held = tmp_path / "heldout.json"
    held.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(inputs, "HELDOUT", held)
    monkeypatch.setattr(simulate, "HELDOUT_SHA256", sha256_file(held))
    monkeypatch.setattr(tune, "load", lambda in_dir, print_train: d)
    monkeypatch.setattr(simulate, "RECIPE", TINY_RECIPE)
    monkeypatch.setattr(simulate, "GOBO_DRAWS", 3)
    out = tmp_path / "tune"
    tune.claim(out)
    key = {"code": "x", "inputs": d.inputs, "environment": tune.environment()}  # as tune keys it
    config = {"name": simulate.CONFIG, "recipe": TINY_RECIPE.params(), "key": key}
    config |= tune.cross_validate(d, TINY_RECIPE)
    (out / "configs" / f"{simulate.CONFIG}.json").write_text(json.dumps(config), encoding="utf-8")
    return d, out, ["--in", str(tmp_path), "--print-train", str(tmp_path), "--tune", str(out)]


def test_simulate_judges_every_draw_and_prints_aggregates_only(simulated, capsys, caplog):
    caplog.set_level(logging.INFO)  # its progress lines too
    assert simulate.main(simulated[2]) == 0
    assert "simulate at abc123" in caplog.text and "k = 2, r = 0 reproduces" in caplog.text
    printed = capsys.readouterr().out
    got = json.loads(printed)
    assert set(got) == {
        *("commit", "heldout.json", "inputs", "environment", "reproduced", "recipe"),
        *("replicates", "gobo_draws", "by_k", "decision"),
    }
    assert got["commit"] == "abc123" and got["reproduced"] == "4-steps2600"
    clauses = {"handwriting_false_struck", "handwriting_recall", "print_recall"}
    clauses.add("print_false_struck")
    for k, n in (("2", 21 * 10), ("3", 35 * 4), ("4", 35 * 1)):  # k of the 7, then 3 of the rest
        part = got["by_k"][k]
        assert set(part) == {
            *("draws_per_replicate", "P", "P_exact", "P_by_replicate", "clauses_holding"),
            *("p_hi", "p_hi_set_by", "no_p_hi"),
        }
        assert part["draws_per_replicate"] == [3 * n] * 3  # with each GoBo draw, for r = 0, 1, 2
        assert len(part["P_by_replicate"]) == 3
        assert list(part["p_hi"]) == ["min", "q05", "q25", "median", "q75", "q95", "max"]
        assert part["no_p_hi"] == 0 and part["p_hi_set_by"] == {"written": 1.0}
        assert set(part["clauses_holding"]) == clauses
    p = {int(k): Fraction(part["P_exact"]) for k, part in got["by_k"].items()}
    assert got["decision"] == simulate.decide(p)
    assert not re.search(r"written-|gobo-", printed + caplog.text)  # no writer, so no draw, shown


def test_simulate_trains_seed_r_leaves_out_from_r_and_shares_one_set_of_gobo_draws(
    simulated, monkeypatch
):
    d = simulated[0]
    trained, judged = [], []
    real_out_of_fold, real_judge = tune.out_of_fold, simulate.judge

    def out_of_fold(d, recipe, left_out=None):
        trained.append((recipe, left_out))
        return real_out_of_fold(d, recipe, left_out)

    def judge(d, scores, written, k, gobo, r, tally):
        judged.append((k, r, gobo))
        return real_judge(d, scores, written, k, gobo, r, tally)

    monkeypatch.setattr(tune, "out_of_fold", out_of_fold)
    monkeypatch.setattr(simulate, "judge", judge)
    assert simulate.main(simulated[2]) == 0
    by_fold, _ = simulate.fit_writers(d)
    order = [(r, k) for r in (0, 1, 2) for k in (2, 3, 4)]  # k = 2, r = 0 first: the check
    assert trained == [
        (dataclasses.replace(TINY_RECIPE, seed=r), simulate.left_out(by_fold, k, r))
        for r, k in order
    ]
    assert [(k, r) for k, r, _ in judged] == [(k, r) for r, k in order]
    assert all(gobo is judged[0][2] for _, _, gobo in judged)  # the same GoBo draws every time


def test_the_left_out_shuffle_and_gobo_draws_are_their_own_fixed_streams():
    """numpy's generator from r for the shuffle, random's from 0 for the GoBo draws, pinned."""
    assert [[sorted(s) for s in simulate.left_out(WRITTEN_FOLDS, 4, r)] for r in range(3)] == [
        [["written-05", "written-14"], ["written-03", "written-07"], ["written-03", "written-07"]],
        [["written-00", "written-01"], ["written-07", "written-12"], ["written-00", "written-12"]],
        [["written-05", "written-14"], ["written-12", "written-14"], ["written-03", "written-12"]],
    ]
    gobo = [f"gobo-{g}" for g in range(22)]
    assert simulate.gobo_draws(gobo, {w: g % 4 for g, w in enumerate(gobo)})[0] == (
        ["gobo-0", "gobo-1", "gobo-5", "gobo-6", "gobo-18", "gobo-19"],
        ["gobo-3", "gobo-8", "gobo-14", "gobo-15", "gobo-17", "gobo-21"],
    )


def test_simulate_refuses_writers_that_leave_a_k_no_draw_before_training(
    simulated, monkeypatch, caplog
):
    d, _, argv = simulated
    keep = np.array([r["writer"] != "written-14" for r in d.hrows])
    fewer = dataclasses.replace(
        d,
        hx=d.hx[keep],
        hrows=[r for r, k in zip(d.hrows, keep) if k],
        hfold=d.hfold[keep],
        shipped_h=d.shipped_h[keep],
    )
    monkeypatch.setattr(tune, "load", lambda *a: fewer)
    monkeypatch.setattr(tune, "out_of_fold", lambda *a: pytest.fail("trained"))
    assert simulate.main(argv) == 2 and "6 written fit writers leave a k no draw" in caplog.text


def test_simulate_judges_nothing_unless_k_2_r_0_reproduces_the_search(
    simulated, monkeypatch, caplog
):
    _, out, argv = simulated
    path = out / "configs" / f"{simulate.CONFIG}.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    monkeypatch.setattr(metrics, "rule", lambda *a: pytest.fail("a draw was judged"))
    path.write_text(json.dumps({**config, "objective": config["objective"] + 1e-9}), "utf-8")
    assert simulate.main(argv) == 2
    assert "does not reproduce" in caplog.text and "in objective; nothing is judged" in caplog.text
    config["loss_by_tenth"][2][-1] += 1e-12
    config["key"]["environment"]["threads"] = 0  # the search ran on another thread count, say
    path.write_text(json.dumps(config), encoding="utf-8")
    assert simulate.main(argv) == 2
    assert "in loss_by_tenth (and in its key's environment); nothing is judged" in caplog.text


def test_the_reproduction_reads_every_field_but_name_recipe_and_key():
    got = {"objective": 1.5, "thresholds": (0.4, 0.5), "eligible": True, "loss_by_tenth": [[0.25]]}
    saved = {"name": "4-steps2600", "recipe": {"steps": 2600}, "key": {"code": "a"}}
    saved |= {**got, "thresholds": [0.4, 0.5]}  # as JSON keeps a tuple
    assert simulate.reproduction(saved, got) == []
    assert simulate.reproduction({**saved, "name": "b", "recipe": {}, "key": {}}, got) == []
    assert simulate.reproduction({**saved, "objective": 1.5000001}, got) == ["objective"]
    assert simulate.reproduction({**saved, "loss_by_tenth": [[0.2500001]]}, got) == [
        "loss_by_tenth"
    ]
    del saved["eligible"]
    assert simulate.reproduction(saved, got) == ["eligible"]  # a field the file lacks
    assert simulate.reproduction({**saved, "eligible": True, "gap": 0.0}, got) == ["gap"]
    assert simulate.reproduction({**saved, "eligible": True, "gap": None}, got) == ["gap"]


@pytest.mark.parametrize("commit", [None, "abc123-dirty"])
def test_simulate_refuses_a_checkout_that_isnt_committed(commit, simulated, monkeypatch, caplog):
    monkeypatch.setattr(simulate, "git_commit", lambda: commit)
    monkeypatch.setattr(tune, "load", lambda *a: pytest.fail("loaded"))
    assert simulate.main(simulated[2]) == 2 and "from a clean checkout" in caplog.text


def test_simulate_refuses_any_heldout_json_but_recipe_2s(simulated, monkeypatch, caplog):
    monkeypatch.setattr(tune, "load", lambda *a: pytest.fail("loaded"))
    inputs.HELDOUT.write_text('{"another": "draw"}', encoding="utf-8")
    assert simulate.main(simulated[2]) == 2 and "is not recipe 2's draw" in caplog.text
    caplog.clear()
    inputs.HELDOUT.unlink()  # as recipe 3 leaves it before its draw
    assert simulate.main(simulated[2]) == 2 and "is not recipe 2's draw" in caplog.text


def test_simulate_runs_on_recipe_2s_draw_and_chosen_config_whatever_follows():
    assert simulate.HELDOUT_SHA256 == (
        "6070b7dfb6f4fe1af01fb51245750dc3e4a1f28afa18aa852bdf59f3d13b1029"
    )
    chosen = {"steps": 2600, "lr": 1e-4, "batch": 64, "seed": 0, "real": 24}
    chosen |= {"written_clean": 0.25, "printed": 24, "augment": True, "reink": True}
    assert simulate.CONFIG == "4-steps2600" and simulate.RECIPE.params() == chosen


def test_simulate_needs_the_searchs_config_to_reproduce(simulated, monkeypatch, caplog):
    _, out, argv = simulated
    monkeypatch.setattr(tune, "load", lambda *a: pytest.fail("loaded"))
    path = out / "configs" / f"{simulate.CONFIG}.json"
    path.write_text("[1]", encoding="utf-8")
    assert simulate.main(argv) == 2 and "is not a config tune wrote" in caplog.text
    caplog.clear()
    path.write_text('{"objective": ', encoding="utf-8")
    assert simulate.main(argv) == 2 and f"can't read {path}" in caplog.text
    caplog.clear()
    path.unlink()
    assert simulate.main(argv) == 2 and "nothing to reproduce" in caplog.text
    (out / "manifest.json").write_text('{"stage": "train"}', encoding="utf-8")
    assert simulate.main(argv) == 2 and "is not a tune output" in caplog.text


def test_simulates_command_line_refuses_with_one_line(simulated, monkeypatch, caplog):
    monkeypatch.setattr(tune, "load", lambda *a: pytest.fail("loaded"))
    monkeypatch.setattr(inputs, "SHIPPED_SHA256", "0" * 64)
    assert simulate.main(simulated[2]) == 2 and "the shipped model is not 0.14.0's" in caplog.text
    find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name: None if name == "torch" else find_spec(name)
    )
    assert simulate.main(simulated[2]) == 2 and "no torch here" in caplog.text


def test_k_3_and_4_leave_out_the_first_written_writers_of_one_shuffle_drawn_from_r():
    for r in range(6):
        assert simulate.left_out(WRITTEN_FOLDS, 2, r) == [set()] * 3
        three, four = simulate.left_out(WRITTEN_FOLDS, 3, r), simulate.left_out(WRITTEN_FOLDS, 4, r)
        assert three == simulate.left_out(WRITTEN_FOLDS, 3, r)  # r fixes it
        for f in range(3):
            fit = {w for g, ws in enumerate(WRITTEN_FOLDS) if g != f for w in ws}
            assert len(three[f]) == 1 and len(four[f]) == 2  # what the final model loses
            assert three[f] <= four[f] <= fit  # k = 4's include k = 3's, all the fit's own
        # One shuffle, not one a fit: its first writer is left out of both fits that hold it, so
        # at k = 3 the three fits lose two writers between them
        lost = set().union(*three)
        assert len(lost) == 2 and sorted(sum(w in s for s in three) for w in lost) == [1, 2]
    drawn = {tuple(map(frozenset, simulate.left_out(WRITTEN_FOLDS, 4, r))) for r in range(6)}
    assert len(drawn) > 1


def test_the_gobo_draws_take_one_writer_per_stratum_and_six_others_the_same_each_run():
    gobo = [f"gobo-{g}" for g in range(22)]
    real = {w: g % 4 for g, w in enumerate(gobo)}
    draws = simulate.gobo_draws(gobo, real)
    assert len(draws) == 100 and draws == simulate.gobo_draws(gobo, real)  # its own seed-0 stream
    blocks = draw.strata(gobo, real, 6)
    for cal, val in draws:
        assert [sum(w in b for w in cal) for b in blocks] == [1] * 6  # one from each stratum
        assert len(set(val)) == 6 and not set(val) & set(cal) and set(val) <= set(gobo)
    assert len({(tuple(cal), tuple(val)) for cal, val in draws}) > 90
    assert {w for cal, _ in draws for w in cal} == set(gobo)  # each drawn sometime


def test_each_draw_sets_p_hi_on_its_pseudo_calibration_and_is_judged_on_its_pseudo_val(
    monkeypatch,
):
    d = _sim_data()
    rng = np.random.default_rng(3)
    p, pp = rng.random(len(d.hrows)), rng.random(len(d.prows))
    at = {id(row): i for i, row in enumerate(d.hrows)}
    calls = []
    real_thresholds, real_rule = train.thresholds, metrics.rule

    def aligned(rows, scores):
        """Each crop with its own scores, the new model's and the shipped model's."""
        i = [at[id(row)] for row in rows]
        return np.array_equal(scores["new"], p[i]) and np.array_equal(
            scores["shipped"], d.shipped_h[i]
        )

    def thresholds(rows, scores, shipped):
        assert aligned(rows, scores) and shipped == d.shipped_at
        got = real_thresholds(rows, scores, shipped)
        calls.append(("cal", {row["writer"] for row in rows}, got[0][1]))
        return got

    def rule(rows, scores, printed_rows, printed, p_hi):
        assert aligned(rows, scores) and printed_rows is d.prows
        assert printed["new"] is pp and printed["shipped"] is d.shipped_p
        calls.append(("val", {row["writer"] for row in rows}, p_hi))
        return real_rule(rows, scores, printed_rows, printed, p_hi)

    monkeypatch.setattr(train, "thresholds", thresholds)
    monkeypatch.setattr(metrics, "rule", rule)
    gobo = [
        (["gobo-0", "gobo-1"], ["gobo-2", "gobo-3"]),
        (["gobo-4", "gobo-5"], ["gobo-6", "gobo-9"]),
    ]
    t = simulate.Tally()
    simulate.judge(d, (p, pp), WRITTEN, 3, gobo, 1, t)
    seen = []
    for kind, writers, value in calls:
        if kind == "cal":
            cal, p_hi = writers, value
            continue
        assert value == {"shipped": d.shipped_at[1], "new": p_hi}  # its calibration's p_hi
        g = next(i for i, (gc, _) in enumerate(gobo) if set(gc) <= cal)
        assert cal - set(gobo[g][0]) <= set(WRITTEN) and len(cal) == 3 + 2
        assert writers - set(WRITTEN) == set(gobo[g][1]) and len(writers & set(WRITTEN)) == 3
        assert not cal & writers
        seen.append((frozenset(cal), frozenset(writers)))
    assert len(seen) == len(set(seen)) == 2 * 35 * 4 == t.draws[1]  # each draw once
    assert len(t.p_hi) == 2 * 35 and sum(t.set_by.values()) == 2 * 35


def test_a_draw_that_cant_be_told_or_whose_calibration_sets_no_p_hi_is_a_fail(monkeypatch):
    d = _sim_data()
    scores = (np.zeros(len(d.hrows)), np.zeros(len(d.prows)))
    gobo = [(["gobo-0"], ["gobo-1"])]
    verdicts = iter([True, None, False] * 12)
    monkeypatch.setattr(
        metrics, "rule", lambda *a: {"a_clause": {"holds": None}, "beats": next(verdicts)}
    )
    t = simulate.Tally()
    simulate.judge(d, scores, WRITTEN, 4, gobo, 2, t)
    assert t.draws == {2: 35} and t.beats == {2: 12} and t.holds == {"a_clause": 0}
    assert simulate.share(t) == Fraction(12, 35)

    def no_recall(*args):
        raise train.StageError("the calibration writers can't set p_hi")

    monkeypatch.setattr(train, "thresholds", no_recall)
    t = simulate.Tally()
    simulate.judge(d, scores, WRITTEN, 4, gobo, 2, t)
    assert t.draws == {2: 35} and t.no_p_hi == 35 and not t.beats and not t.p_hi
    assert simulate.share(t) == 0


def test_p_is_the_share_of_draws_that_beat_averaged_over_r():
    t = simulate.Tally(draws=Counter({0: 10, 1: 10, 2: 10}), beats=Counter({0: 5, 1: 2}))
    assert simulate.share(t) == Fraction(7, 30)


def test_the_entrys_rule_sets_k_and_go_exactly():
    F = Fraction
    assert simulate.decide({2: F(2, 5), 3: F(1, 2), 4: F(1, 2)}) == {
        "k": 3,
        "at_least_50": True,
        "at_least_10_above_P2": True,
        "go": True,
    }  # a tie goes to 3, and exactly 50% and exactly 10 points above go
    assert simulate.decide({2: F(0), 3: F(1, 2), 4: F(1, 2) + F(1, 10**6)})["k"] == 4
    assert not simulate.decide({2: F(2, 5) + F(1, 10**6), 3: F(1, 2), 4: F(0)})["go"]
    assert not simulate.decide({2: F(0), 3: F(1, 2) - F(1, 10**6), 4: F(0)})["go"]
    assert simulate.decide({2: F(9, 10), 3: F(1), 4: F(1)})["go"]


def test_a_left_out_writer_never_reaches_its_folds_fit(monkeypatch):
    d = _sim_data()
    fits = []
    real_fit = model.fit

    def spy(net, hwg, printed, recipe, **kw):
        fits.append({r["writer"] for r in hwg[1]})
        return real_fit(net, hwg, printed, recipe, **kw)

    monkeypatch.setattr(model, "fit", spy)
    out = [{"written-00"}, {"written-05", "written-12"}, set()]
    tune.out_of_fold(d, TINY_RECIPE, out)
    everyone = {r["writer"] for r in d.hrows}
    for f, fit in enumerate(fits):
        fold = {r["writer"] for r, g in zip(d.hrows, d.hfold) if g == f}
        assert fit == everyone - fold - out[f]
