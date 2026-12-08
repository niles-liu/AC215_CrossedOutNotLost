"""The Vertex pipeline and its step wrapper, without Google Cloud: the pipeline compiles to a
spec that wires the five steps as intended, and the wrapper moves a stage's folder as one tar and
publishes only a model the gate passed."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

spec = importlib.util.spec_from_file_location("vertex_step", ROOT / "src/pipeline/vertex/step.py")
assert spec is not None and spec.loader is not None
step = importlib.util.module_from_spec(spec)
spec.loader.exec_module(step)

kfp = pytest.importorskip("kfp")
yaml = pytest.importorskip("yaml")


class FakeBlob:
    def __init__(self, store: dict[str, bytes], name: str):
        self.store, self.name = store, name

    def upload_from_filename(self, path: str, if_generation_match: int | None = None) -> None:
        if if_generation_match == 0 and self.name in self.store:
            from google.api_core.exceptions import PreconditionFailed

            raise PreconditionFailed("exists")
        self.store[self.name] = Path(path).read_bytes()

    def download_to_filename(self, path: str) -> None:
        Path(path).write_bytes(self.store[self.name])


class FakeBucket:
    name = "bucket"

    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}

    def blob(self, name: str) -> FakeBlob:
        return FakeBlob(self.store, name)


def test_stage_commands_match_the_dockerfiles():
    data = Path("/tmp/data")
    assert step.stage_command("hwg", data, []) == [
        "python", "-m", "pipeline.hwg", "--out", "/tmp/data/hwg",
    ]  # fmt: skip
    assert step.stage_command("train", data, ["--steps", "0"]) == [
        "python", "-m", "pipeline.train",
        "--in", "/tmp/data/hwg", "--printed", "/tmp/data/printed",
        "--print-train", "/tmp/data/printtrain", "--out", "/tmp/data/train", "--steps", "0",
    ]  # fmt: skip
    assert step.stage_command("gate", data, []) == [
        "python", "-m", "pipeline.train.gate", "--in", "/tmp/data/train", "--out", "/tmp/data/gate",
    ]  # fmt: skip
    assert step.INPUTS["gate"] == ["train"]


def test_split_gs():
    assert step.split_gs("gs://b/training/run/") == ("b", "training/run")
    with pytest.raises(SystemExit):
        step.split_gs("s3://b/x")


def test_output_round_trips_through_one_tar(tmp_path):
    out = tmp_path / "hwg"
    (out / "crops").mkdir(parents=True)
    (out / "manifest.json").write_text('{"stage": "hwg"}')
    (out / "crops" / "a.png").write_bytes(b"png")
    bucket = FakeBucket()
    step.store_output(bucket, "training/r", "hwg", out, tmp_path)
    assert list(bucket.store) == ["training/r/hwg.tar"]

    data = tmp_path / "data"
    data.mkdir()
    step.fetch_inputs(bucket, "training/r", ["hwg"], data, tmp_path)
    assert (data / "hwg" / "manifest.json").read_text() == '{"stage": "hwg"}'
    assert (data / "hwg" / "crops" / "a.png").read_bytes() == b"png"


def test_train_output_also_goes_up_unpacked_without_wandb(tmp_path):
    out = tmp_path / "train"
    (out / "wandb" / "run").mkdir(parents=True)
    (out / "wandb" / "run" / "log").write_text("offline")
    (out / "metrics.json").write_text("{}")
    bucket = FakeBucket()
    step.store_output(bucket, "training/r", "train", out, tmp_path)
    assert sorted(bucket.store) == ["training/r/train.tar", "training/r/train/metrics.json"]


def test_a_link_out_of_the_folder_is_left_out_so_the_next_step_can_unpack(tmp_path):
    out = tmp_path / "train"
    (out / "wandb" / "run" / "logs").mkdir(parents=True)
    (out / "wandb" / "run" / "logs" / "debug.log").write_text("log")
    (out / "wandb" / "run" / "logs" / "debug-core.log").symlink_to("/root/.cache/wandb/core.log")
    (out / "metrics.json").write_text("{}")
    step.pack(out, tmp_path / "train.tar")
    step.unpack(tmp_path / "train.tar", tmp_path / "data")
    logs = tmp_path / "data" / "train" / "wandb" / "run" / "logs"
    assert sorted(p.name for p in logs.iterdir()) == ["debug.log"]
    assert (tmp_path / "data" / "train" / "metrics.json").read_text() == "{}"


def gate_output(tmp_path, passed: bool):
    out = tmp_path / "gate"
    out.mkdir()
    (out / "gate.json").write_text(f'{{"passed": {str(passed).lower()}}}')
    (out / "manifest.json").write_text('{"stage": "gate"}')
    if passed:
        (out / "model").mkdir()
        (out / "model" / "strike_verdict_cnn.onnx").write_bytes(b"onnx")
        (out / "model" / "strike_verdict_cnn.meta.json").write_text("{}")
    return out


def test_a_model_the_gate_passed_is_published_under_its_run_once(tmp_path, capsys):
    bucket = FakeBucket()
    run = "training/2026-12-07-abc1234"
    step.store_output(bucket, run, "gate", gate_output(tmp_path, True), tmp_path)
    published = [k for k in bucket.store if k.startswith("models/")]
    folder = "models/strikenet/2026-12-07-abc1234"
    # The verdict last: a folder with gate.json in it is complete.
    assert published == [
        f"{folder}/strike_verdict_cnn.meta.json",
        f"{folder}/strike_verdict_cnn.onnx",
        f"{folder}/gate.json",
    ]
    assert sorted(set(bucket.store) - set(published)) == [f"{run}/gate.json", f"{run}/gate.tar"]
    assert bucket.store[f"{folder}/strike_verdict_cnn.onnx"] == b"onnx"

    again = tmp_path / "again"
    again.mkdir()
    with pytest.raises(SystemExit) as refused:
        step.store_output(bucket, run, "gate", gate_output(again, True), again)
    assert refused.value.code == 2  # a refusal, as the wrapper's exit codes go
    assert "new --run" in capsys.readouterr().err


def test_a_rejected_model_publishes_only_the_verdict(tmp_path):
    bucket = FakeBucket()
    step.store_output(bucket, "training/r", "gate", gate_output(tmp_path, False), tmp_path)
    assert sorted(bucket.store) == ["training/r/gate.json", "training/r/gate.tar"]


def test_pipeline_compiles_with_five_steps(tmp_path):
    from kfp import compiler

    from src.pipeline.vertex.pipeline import make_pipeline

    path = tmp_path / "training.yaml"
    compiler.Compiler().compile(make_pipeline("abc1234"), str(path))
    spec = yaml.safe_load(path.read_text())
    tasks = spec["root"]["dag"]["tasks"]
    assert set(tasks) == {"hwg", "printed", "printtrain", "custom-training-job", "gate"}
    assert set(tasks["custom-training-job"]["dependentTasks"]) == {"hwg", "printed", "printtrain"}
    assert tasks["gate"]["dependentTasks"] == ["custom-training-job"]
    images = {
        c["image"] for c in spec["deploymentSpec"]["executors"].values() for c in [c["container"]]
    }
    repo = "us-central1-docker.pkg.dev/ac215-group8/climate-data-rescue"
    assert f"{repo}/pipeline-hwg:abc1234" in images
    assert f"{repo}/pipeline-printed:abc1234" in images
    text = path.read_text()
    assert f"{repo}/pipeline-train:abc1234" in text
    assert "WANDB_API_KEY" in text
    # The data steps call the wrapper with the system python by its full path; so does the custom
    # job's container, which the launcher executor carries in its worker_pool_specs argument.
    steps = [c["container"] for c in spec["deploymentSpec"]["executors"].values()]
    data_steps = [c for c in steps if "/pipeline-" in c["image"]]
    assert len(data_steps) == 4
    assert all(
        c["command"][-2:] == ["/usr/local/bin/python3", "/app/vertex_step.py"] for c in data_steps
    )
    gate_step = next(c for c in data_steps if c["args"][0] == "gate")
    assert gate_step["image"] == f"{repo}/pipeline-train:abc1234"
    assert text.count("/usr/local/bin/python3") >= 5
    for task in tasks.values():
        assert task["cachingOptions"] == {}
