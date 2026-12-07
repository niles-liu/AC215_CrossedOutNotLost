"""The gate after train: only a model whose metrics.json says it beats the shipped one goes on,
with the meta it was scored at."""

import json
from pathlib import Path

import pytest

from src.pipeline.common import sha256_file
from src.pipeline.train import gate

CLAUSES = ("handwriting_false_struck", "handwriting_recall", "print_recall", "print_false_struck")


def metrics(
    beats: bool | None, holds: dict[str, bool | None] | None = None, trained=True, limit=None
) -> dict:
    holds = holds or dict.fromkeys(CLAUSES, beats)
    models = {"shipped": {"version": "v3-corpus", "sha256": "a" * 64}}
    judged: dict = {"shipped": [0.15, 0.85]}
    if trained:
        models["new"] = {"version": "v3-corpus+hwg-r2", "sha256": "b" * 64}
        judged["new"] = [0.1, 0.654]
    return {
        "params": {"steps": 3000 if trained else 0, "limit": limit},
        "models": models,
        "thresholds": {"judged": judged, "matched": None, "conformal": {}},
        "rule": {**{c: {"clause": c, "holds": h} for c, h in holds.items()}, "beats": beats},
    }


def train_output(tmp_path: Path, result: dict, trained: bool = True) -> Path:
    out = tmp_path / "train"
    out.mkdir()
    (out / "metrics.json").write_text(json.dumps(result), encoding="utf-8")
    if trained:
        (out / "strike_verdict_cnn.onnx").write_bytes(b"onnx graph")
        (out / "strike_verdict_cnn.meta.json").write_text('{"p_hi": 0.654}', encoding="utf-8")
    outputs = {p.name: sha256_file(p) for p in sorted(out.iterdir())}
    manifest = {"stage": "train", "data_version": "v1", "outputs": outputs}
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return out


def run_gate(in_dir: Path, tmp_path: Path) -> tuple[int, Path]:
    out = tmp_path / "gate"
    return gate.main(["--in", str(in_dir), "--out", str(out)]), out


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_model_that_beats_the_shipped_one_passes_with_the_meta_it_was_scored_at(tmp_path):
    train = train_output(tmp_path, metrics(True))
    code, out = run_gate(train, tmp_path)
    assert code == 0
    verdict = read(out / "gate.json")
    assert verdict["passed"] is True
    assert verdict["clauses"] == dict.fromkeys(CLAUSES, True)
    assert verdict["thresholds"]["new"] == [0.1, 0.654]
    for name in gate.MODEL_FILES:
        assert (out / "model" / name).read_bytes() == (train / name).read_bytes()
    manifest = read(out / "manifest.json")
    assert (manifest["stage"], manifest["passed"], manifest["data_version"]) == ("gate", True, "v1")
    assert manifest["inputs"]["strike_verdict_cnn.meta.json"] == sha256_file(
        train / "strike_verdict_cnn.meta.json"
    )


def test_a_model_failing_one_clause_is_rejected_and_nothing_goes_on(tmp_path):
    holds = dict.fromkeys(CLAUSES, True) | {"handwriting_recall": False}
    code, out = run_gate(train_output(tmp_path, metrics(False, holds)), tmp_path)
    assert code == 0
    verdict = read(out / "gate.json")
    assert verdict["passed"] is False
    assert verdict["reason"] == "handwriting_recall does not hold"
    assert not (out / "model").exists()
    assert read(out / "manifest.json")["passed"] is False


def test_an_undecided_rule_is_a_rejection(tmp_path):
    holds = dict.fromkeys(CLAUSES, True) | {"print_recall": None}
    code, out = run_gate(train_output(tmp_path, metrics(None, holds)), tmp_path)
    assert code == 0
    assert read(out / "gate.json")["reason"] == "print_recall could not be told"
    assert not (out / "model").exists()


def test_a_run_judged_on_a_sample_passes_nothing(tmp_path):
    code, out = run_gate(train_output(tmp_path, metrics(True, limit=500)), tmp_path)
    assert code == 0
    verdict = read(out / "gate.json")
    assert verdict["passed"] is False and "--limit 500" in verdict["reason"]
    assert not (out / "model").exists()


def test_a_run_that_trained_nothing_passes_nothing(tmp_path):
    train = train_output(tmp_path, metrics(None, trained=False), trained=False)
    code, out = run_gate(train, tmp_path)
    assert code == 0
    verdict = read(out / "gate.json")
    assert verdict["passed"] is False and "no model was trained" in verdict["reason"]


@pytest.mark.parametrize("name", ["metrics.json", "strike_verdict_cnn.meta.json"])
def test_a_file_train_did_not_record_is_refused(tmp_path, name):
    train = train_output(tmp_path, metrics(True))
    (train / name).write_text('{"p_hi": 0.5}', encoding="utf-8")
    code, out = run_gate(train, tmp_path)
    assert code == 2
    assert not out.exists()


def test_a_pass_with_no_model_beside_it_is_refused(tmp_path):
    train = train_output(tmp_path, metrics(True), trained=False)
    code, out = run_gate(train, tmp_path)
    assert code == 2
    assert not out.exists()


def test_a_folder_train_did_not_write_is_refused(tmp_path):
    folder = tmp_path / "printed"
    folder.mkdir()
    (folder / "manifest.json").write_text('{"stage": "printed"}', encoding="utf-8")
    assert run_gate(folder, tmp_path)[0] == 2


def test_a_train_manifest_that_recorded_no_metrics_is_refused(tmp_path):
    train = train_output(tmp_path, metrics(True))
    manifest = read(train / "manifest.json")
    del manifest["outputs"]["metrics.json"]
    (train / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert run_gate(train, tmp_path)[0] == 2
