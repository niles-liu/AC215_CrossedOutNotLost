import importlib.util
import io
import json
import re
import shutil
import types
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
from pdf_strikethrough import cnn, std_crop  # noqa: E402

from src.pipeline.common import read_jsonl, sha256_file, write_jsonl  # noqa: E402
from src.pipeline.printed import __main__ as printed_stage  # noqa: E402
from src.pipeline.train import __main__ as train  # noqa: E402
from src.pipeline.train import data, metrics, model  # noqa: E402

SHIPPED_ONNX = train.SHIPPED / "strike_verdict_cnn.onnx"
SHIPPED_META = json.loads((train.SHIPPED / "strike_verdict_cnn.meta.json").read_text("utf-8"))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("WANDB_MODE", "disabled")
    monkeypatch.setenv("GIT_COMMIT", "abc123")
    yield
    cnn.set_model_dir(None)


@pytest.fixture
def stage(hwg_out, printed_out, monkeypatch, tmp_path):
    """The stage on hwg's fake output and the tiny printed build: (exit code, --out)."""
    in_dir, split = hwg_out
    monkeypatch.setattr(train, "SPLIT", split)
    monkeypatch.setattr(train, "SPLIT_SHA256", sha256_file(split))

    def go(*flags, in_dir=in_dir, printed=printed_out):
        out = tmp_path / "train"
        argv = ["--in", str(in_dir), "--printed", str(printed), "--out", str(out), *flags]
        return train.main(argv), out

    return go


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


def test_batchnorm_stays_the_identity_while_the_rest_trains():
    net = model.load_shipped(SHIPPED_ONNX)
    before = {k: v.clone() for k, v in net.state_dict().items()}
    x = data.pack(np.random.default_rng(4).random((8, 32, 160), dtype=np.float32))
    y = np.array([1, 0] * 4, dtype=np.float32)
    model.fine_tune(net, x, y, epochs=1, lr=1e-2, batch=8, seed=0, log=lambda *a: None)
    after = net.state_dict()
    batchnorm = [k for k in before if k.split(".")[1] in ("1", "5", "9")]
    assert len(batchnorm) == 15
    assert all(torch.equal(before[k], after[k]) for k in batchnorm)
    assert all(not torch.equal(before[k], after[k]) for k in before if k not in batchnorm)


def test_packed_crops_unpack_to_std_crops_bit_for_bit():
    rng = np.random.default_rng(5)
    for h, w, paper in ((20, 50, 255), (40, 400, 255), (33, 12, 255), (30, 160, 200)):
        raw = np.where(rng.random((h, w)) < 0.2, rng.integers(0, 90, (h, w)), paper)
        std = std_crop(raw.astype(np.uint8))
        assert np.array_equal(data.unpack(data.pack(std)), std)


def test_epochs_0_scores_the_shipped_model_alone(stage, hwg_out, printed_out):
    code, out = stage("--epochs", "0")
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "metrics.json"]
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert result["models"] == {"shipped": {"version": "v3-corpus", "sha256": train.SHIPPED_SHA256}}
    assert result["rule"]["beats"] is None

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
    assert manifest["git_commit"] == "abc123" and manifest["params"]["epochs"] == 0
    assert manifest["inputs"]["hwg/val/crops.jsonl"] == sha256_file(hwg_out[0] / "val/crops.jsonl")
    assert manifest["inputs"]["printed/crops.jsonl"] == sha256_file(printed_out / "crops.jsonl")
    assert manifest["crops"]["val"] == len(val)


def test_a_limit_run_on_hwgs_fake_zip(stage):
    code, out = stage("--epochs", "2", "--limit", "6", "--batch", "4", "--seed", "3")
    assert code == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["crops"] == {"train": 6, "val": 6, "printed": 6}
    assert len(manifest["epoch_losses"]) == 2
    assert manifest["torch"]["threads"] == torch.get_num_threads() and manifest["platform"]
    assert set(manifest["outputs"]) == {
        "metrics.json",
        "strike_verdict_cnn.meta.json",
        "strike_verdict_cnn.onnx",
    }
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    new = result["models"]["new"]
    assert new["sha256"] == manifest["outputs"]["strike_verdict_cnn.onnx"] != train.SHIPPED_SHA256
    assert new["version"] == "v3-corpus+hwg"
    assert result["params"]["limit"] == 6  # a quick run's verdict says it is one

    # The same flags give the same model.
    assert stage("--epochs", "2", "--limit", "6", "--batch", "4", "--seed", "3")[0] == 0
    rerun = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert rerun["outputs"] == manifest["outputs"]


def test_limit_draws_each_input_on_its_own(stage, hwg_copy):
    def compared():
        code, out = stage("--epochs", "0", "--limit", "6", in_dir=hwg_copy)
        assert code == 0
        result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
        return result["hwg_val"], result["printed"]

    before = compared()
    rows = read_jsonl(hwg_copy / "train" / "crops.jsonl")
    assert len(rows) > 6 and len(read_jsonl(hwg_copy / "val" / "crops.jsonl")) > 6
    write_jsonl(hwg_copy / "train" / "crops.jsonl", rows[:3])  # train now needs no draw
    _rerecord(hwg_copy)
    assert compared() == before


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
    assert stage("--epochs", "0", in_dir=hwg_copy)[0] == 2  # edited after hwg wrote it
    assert "not the one its manifest records" in caplog.text
    _rerecord(hwg_copy)  # as an hwg that wrote the crop would
    # --limit draws from the rows checked, never instead of them
    code, out = stage("--epochs", "0", "--limit", "1", in_dir=hwg_copy)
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
    code, out = stage("--epochs", "0", in_dir=hwg_copy)
    assert code == 2 and not out.exists()
    assert re.search(reason, caplog.text)


def test_a_bad_printed_output_or_another_split_is_refused(
    stage, hwg_out, printed_out, tmp_path, monkeypatch, caplog
):
    assert stage("--epochs", "0", printed=hwg_out[0])[0] == 2
    assert "not a printed output" in caplog.text
    bad = tmp_path / "printed"
    shutil.copytree(printed_out, bad)
    _edit(bad / "crops.jsonl", lambda r: r.pop("strata"))
    _rerecord(bad)
    assert stage("--epochs", "0", printed=bad)[0] == 2
    assert "no strata" in caplog.text
    shutil.rmtree(bad)
    shutil.copytree(printed_out, bad)
    _edit(bad / "crops.jsonl", lambda r: r.update(strata="E1"))  # would count strata E and 1
    _rerecord(bad)
    assert stage("--epochs", "0", printed=bad)[0] == 2
    assert "strata of the wrong type" in caplog.text

    # A build from any seed but Niles's, G0's above all, is never compared on
    assert train.PRINTED_SEED == printed_stage.SEED
    other_seed = tmp_path / "other-seed"
    shutil.copytree(printed_out, other_seed)
    manifest = json.loads((other_seed / "manifest.json").read_text(encoding="utf-8"))
    manifest["params"]["seed"] = 20261008
    (other_seed / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert stage("--epochs", "0", printed=other_seed)[0] == 2
    assert "was not built from seed 20261104" in caplog.text

    other = tmp_path / "split.json"
    other.write_text(hwg_out[1].read_text(encoding="utf-8") + "\n", encoding="utf-8")
    monkeypatch.setattr(train, "SPLIT", other)
    assert stage("--epochs", "0")[0] == 2
    assert "is not the split drawn with seed 8" in caplog.text  # split.json was redrawn
    monkeypatch.setattr(train, "SPLIT_SHA256", sha256_file(other))
    assert stage("--epochs", "0")[0] == 2
    assert "was not split by" in caplog.text  # hwg's output is from another split


def test_another_shipped_model_is_refused(stage, monkeypatch, caplog):
    monkeypatch.setattr(train, "SHIPPED_SHA256", "0" * 64)
    assert stage("--epochs", "0")[0] == 2
    assert "not the model pdf-strikethrough-detect 0.14.0 ships" in caplog.text


def test_training_without_torch_is_refused(stage, monkeypatch, caplog):
    find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name: None if name == "torch" else find_spec(name)
    )
    assert stage("--epochs", "1")[0] == 2
    assert "no torch here" in caplog.text


def test_a_wandb_folder_is_not_wandb(stage, monkeypatch, caplog):
    # what find_spec returns in an environment without wandb, run where W&B once wrote wandb/
    namespace = types.SimpleNamespace(origin=None)
    find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name: namespace if name == "wandb" else find_spec(name)
    )
    assert stage("--epochs", "0")[0] == 2
    assert "no wandb here" in caplog.text


def test_a_mistyped_wandb_mode_is_refused(stage, monkeypatch, caplog):
    monkeypatch.setenv("WANDB_MODE", "ofline")
    wandb.teardown()  # W&B reads WANDB_* once a process, at its first run
    try:
        assert stage("--epochs", "0")[0] == 2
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
    code, out = stage("--epochs", "0")
    assert code == 0
    assert json.loads((out / "manifest.json").read_text(encoding="utf-8"))["wandb"] == link


def test_a_crop_too_large_to_open_is_refused(stage, monkeypatch, caplog):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)  # every crop is past twice this
    assert stage("--epochs", "0")[0] == 2
    assert "decompression bomb" in caplog.text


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
    "init, epochs, reason",
    [
        (_no_run, "0", "would not start"),
        (lambda *a, **k: _DeadRun(), "1", "stopped during the run"),  # in the loss log
        (lambda *a, **k: _DeadRun(), "0", "stopped during the run"),  # at finish
    ],
)
def test_a_wandb_failure_is_refused(init, epochs, reason, stage, monkeypatch, caplog):
    monkeypatch.setattr(train, "init_run", init)
    code, out = stage("--epochs", epochs)
    assert code == 2 and not out.exists()
    assert reason in caplog.text


@pytest.mark.parametrize(
    "flags",
    [
        ["--epochs", "-1"],
        ["--lr", "0"],
        ["--lr", "inf"],
        ["--batch", "0"],
        ["--limit", "0"],
        ["--seed", "-1"],
        ["--seed", str(2**32)],
    ],
)
def test_bad_flags_exit_2(flags, stage):
    with pytest.raises(SystemExit) as e:
        stage(*flags)
    assert e.value.code == 2


def _rows(source, label, n):
    return [{"source": source, "label": label, "writer": f"{source}-0", "strata": []}] * n


def test_the_rule_counts_exactly_at_its_bounds():
    val_rows = [
        *_rows("written", "struck", 4),
        *_rows("gobo", "struck", 2),
        *_rows("written", "clean", 200),
        *_rows("synthetic", "clean", 200),
    ]
    printed_rows = [*_rows("printed", "struck", 100), *_rows("printed", "clean", 100)]

    def scores(called):
        """p 1 for the first k of each run of n rows, 0 for the rest."""
        return np.array([p for n, k in called for p in [1.0] * k + [0.0] * (n - k)])

    val = {
        "shipped": scores([(4, 2), (2, 1), (200, 0), (200, 0)]),
        "new": scores([(4, 3), (2, 2), (200, 1), (200, 1)]),
    }
    prn = {"shipped": scores([(100, 50), (100, 0)]), "new": scores([(100, 49), (100, 1)])}
    rule = metrics.rule(val_rows, val, printed_rows, prn, 0.85)
    assert rule["handwriting_recall"]["written"] == {
        "n": 4,
        "shipped": 2,
        "new": 3,
        "change_points": 25.0,
        "holds": True,
    }
    assert rule["handwriting_false_struck"]["synthetic"]["holds"]  # exactly 0.5 points
    assert rule["print_recall"]["holds"] and rule["print_false_struck"]["holds"]  # exactly 1
    assert rule["beats"] is True

    # "Print no worse": print getting better holds, however much
    better = scores([(100, 60), (100, 0)])
    assert metrics.rule(val_rows, val, printed_rows, {**prn, "new": better}, 0.85)["beats"]

    good = dict(val)
    val["new"] = scores([(4, 3), (2, 1), (200, 1), (200, 2)])  # gobo level, synthetic +1 point
    rule = metrics.rule(val_rows, val, printed_rows, prn, 0.85)
    assert rule["handwriting_recall"]["written"]["holds"]
    assert rule["handwriting_recall"]["gobo"]["holds"] is False
    assert rule["handwriting_recall"]["holds"] is False  # each source must hold
    assert rule["handwriting_false_struck"]["holds"] is False
    assert rule["beats"] is False

    prn["new"] = scores([(100, 48), (100, 2)])  # print 2 points worse both ways
    rule = metrics.rule(val_rows, good, printed_rows, prn, 0.85)
    assert rule["print_recall"]["holds"] is False and rule["print_false_struck"]["holds"] is False
    assert rule["handwriting_recall"]["holds"] and rule["beats"] is False

    # No written strikes: their part can't be told, so the clause holds only if nothing fails
    no_written = val_rows[4:], {k: v[4:] for k, v in good.items()}
    assert metrics.rule(*no_written, printed_rows, prn, 0.85)["beats"] is False
    prn["new"] = scores([(100, 49), (100, 1)])
    rule = metrics.rule(*no_written, printed_rows, prn, 0.85)
    assert rule["handwriting_recall"]["written"]["holds"] is None
    assert rule["handwriting_recall"]["holds"] is None and rule["beats"] is None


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
    val = metrics.hwg_val(rows, {"shipped": np.array([0.9, 0.5, 0.1, 0.95, 0.95, 0.2])}, 0.15, 0.85)
    written = val["by_source"]["written"]
    assert written["struck"] == {"n": 2, "at_p_hi": {"shipped": 0.5}, "between": {"shipped": 0.5}}
    assert written["auc"] == {"shipped": 1.0}
    assert val["by_source"]["synthetic"]["auc"] == {"shipped": 0.5}  # a tie
    assert val["by_source"]["gobo"]["auc"] == {"shipped": None}  # no clean crop
    assert set(val["by_writer"]) == {"written-02", "written-08", "gobo-1"}
    assert set(val["by_writer"]["gobo-1"]) == {"synthetic", "gobo"}  # never pooled
    assert val["by_writer"]["gobo-1"]["gobo"]["struck"]["at_p_hi"] == {"shipped": 0.0}

    rows = [
        {"label": "struck", "strata": ["E1", "S3"]},
        {"label": "clean", "strata": ["N2"]},
        {"label": "clean", "strata": []},
    ]
    printed = metrics.printed(rows, {"shipped": np.array([0.9, 0.9, 0.1])}, 0.15, 0.85)
    assert printed["pooled"]["clean"]["at_p_hi"] == {"shipped": 0.5}
    assert {s: g["n"] for s, g in printed["by_stratum"].items()} == {"E1": 1, "S3": 1, "N2": 1}
    assert printed["by_stratum"]["N2"]["at_p_hi"] == {"shipped": 1.0}


def test_auc_counts_ties_as_half():
    rng = np.random.default_rng(6)
    struck, clean = rng.integers(0, 5, 40) / 4, rng.integers(0, 5, 30) / 4
    pairs = (struck[:, None] > clean[None, :]) + 0.5 * (struck[:, None] == clean[None, :])
    assert metrics.auc(struck, clean) == round(float(pairs.mean()), 4)
    assert metrics.auc(struck, clean[:0]) is None
