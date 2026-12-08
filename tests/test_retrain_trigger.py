"""The retraining workflow starts on every path the training images are built from."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("hwg", "printed", "train", "vertex")


def trigger_paths() -> list[str]:
    workflow = yaml.safe_load((ROOT / ".github/workflows/retrain.yaml").read_text())
    # YAML reads the key `on` as the boolean True.
    return workflow[True]["push"]["paths"]


def covered(path: str, patterns: list[str]) -> bool:
    return any(
        path == p or (p.endswith("/**") and path.startswith(p[:-2]))
        for p in patterns
        if not p.startswith("!")
    )


def test_every_source_an_image_copies_starts_a_run():
    paths = trigger_paths()
    copied = set()
    for stage in STAGES:
        dockerfile = (ROOT / "src/pipeline" / stage / "Dockerfile").read_text()
        for line in dockerfile.splitlines():
            if line.startswith("COPY ") and "--from=" not in line:
                copied.update(s for s in line.split()[1:-1] if s.startswith("src/"))
    assert copied
    missing = sorted(s for s in copied if not covered(s, paths))
    assert not missing, f"retrain.yaml does not watch {missing}"


def test_the_build_the_workflow_runs_is_watched():
    workflow = (ROOT / ".github/workflows/retrain.yaml").read_text()
    config = re.search(r"--config (\S+)", workflow)
    assert config and covered(config.group(1), trigger_paths())


def test_documents_and_the_test_set_start_nothing():
    paths = trigger_paths()
    assert "!**/*.md" in paths
    assert "!data/ingest.dvc" in paths
    assert paths.index("!data/ingest.dvc") > paths.index("data/*.dvc")
