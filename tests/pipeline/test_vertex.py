"""The Vertex pipeline and its step wrapper, without Google Cloud: the pipeline compiles to a
spec that wires the four steps as intended, and the wrapper moves a stage's folder as one tar."""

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

    def upload_from_filename(self, path: str) -> None:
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


def test_pipeline_compiles_with_four_steps(tmp_path):
    from kfp import compiler

    from src.pipeline.vertex.pipeline import make_pipeline

    path = tmp_path / "training.yaml"
    compiler.Compiler().compile(make_pipeline("abc1234"), str(path))
    spec = yaml.safe_load(path.read_text())
    tasks = spec["root"]["dag"]["tasks"]
    assert set(tasks) == {"hwg", "printed", "printtrain", "custom-training-job"}
    assert set(tasks["custom-training-job"]["dependentTasks"]) == {"hwg", "printed", "printtrain"}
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
    assert len(data_steps) == 3
    assert all(
        c["command"][-2:] == ["/usr/local/bin/python3", "/app/vertex_step.py"] for c in data_steps
    )
    assert text.count("/usr/local/bin/python3") >= 4
    for task in tasks.values():
        assert task["cachingOptions"] == {}
