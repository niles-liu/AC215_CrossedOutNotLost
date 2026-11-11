import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from src.pipeline.common import (
    StageError,
    git_commit,
    read_jsonl,
    require_upstream,
    stage_output,
)


def write_stage(path, stage, files=()):
    path.mkdir(parents=True, exist_ok=True)
    (path / "manifest.json").write_text(json.dumps({"stage": stage}))
    for name in files:
        (path / name).write_text("x")


def test_a_rerun_replaces_the_previous_output_and_drops_its_stale_files(tmp_path):
    out = tmp_path / "evaluate"
    write_stage(out, "evaluate", ["hist.png"])
    with stage_output(out, "evaluate") as work:
        (work / "metrics.json").write_text("{}")
    assert sorted(p.name for p in out.iterdir()) == ["metrics.json"]
    assert [p.name for p in tmp_path.iterdir()] == ["evaluate"]


def test_an_empty_folder_is_accepted(tmp_path):
    (tmp_path / "out").mkdir()
    with stage_output(tmp_path / "out", "baseline") as work:
        (work / "scores.jsonl").write_text("")
    assert (tmp_path / "out" / "scores.jsonl").exists()


@pytest.mark.parametrize(
    "contents",
    [
        lambda d: write_stage(d, "ingest", ["uos.txt"]),
        lambda d: (d / "notes.txt").write_text("keep"),
        lambda d: (d / "manifest.json").write_text("{cut short"),
    ],
)
def test_a_folder_some_other_stage_or_person_wrote_is_refused_and_left_alone(tmp_path, contents):
    out = tmp_path / "data"
    out.mkdir()
    contents(out)
    before = sorted(p.name for p in out.iterdir())
    with pytest.raises(StageError, match="not replacing"):
        with stage_output(out, "preprocess"):
            pass
    assert sorted(p.name for p in out.iterdir()) == before


def test_a_failed_run_keeps_the_last_good_output(tmp_path):
    out = tmp_path / "baseline"
    write_stage(out, "baseline", ["scores.jsonl"])
    with pytest.raises(RuntimeError):
        with stage_output(out, "baseline") as work:
            (work / "half.jsonl").write_text("")
            raise RuntimeError("model crashed")
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "scores.jsonl"]
    assert [p.name for p in tmp_path.iterdir()] == ["baseline"]


def test_a_mounted_output_folder_is_refused_and_left_alone(tmp_path, monkeypatch):
    out = tmp_path / "baseline"
    write_stage(out, "baseline", ["scores.jsonl"])
    monkeypatch.setattr(os.path, "ismount", lambda p: Path(p) == out)
    with pytest.raises(StageError, match="mount point"):
        with stage_output(out, "baseline"):
            pass
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "scores.jsonl"]


def test_the_wrong_upstream_is_refused(tmp_path):
    write_stage(tmp_path, "ingest")
    with pytest.raises(StageError, match="not a preprocess output"):
        require_upstream(tmp_path, "preprocess")
    with pytest.raises(StageError, match="no manifest.json"):
        require_upstream(tmp_path / "missing", "preprocess")


@pytest.mark.parametrize("text, reason", [("{not json", "can't be read"), ("[]", "not a stage")])
def test_a_garbled_manifest_is_refused(tmp_path, text, reason):
    (tmp_path / "manifest.json").write_text(text)
    with pytest.raises(StageError, match=reason):
        require_upstream(tmp_path, "preprocess")


def test_out_as_dot_a_link_or_beside_a_killed_runs_folders_works(tmp_path, monkeypatch):
    (tmp_path / "here").mkdir()
    monkeypatch.chdir(tmp_path / "here")
    with stage_output(Path("."), "evaluate") as work:
        (work / "metrics.json").write_text("{}")
    assert [p.name for p in (tmp_path / "here").iterdir()] == ["metrics.json"]

    (tmp_path / "target").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "target")
    with stage_output(tmp_path / "link", "evaluate") as work:
        (work / "metrics.json").write_text("{}")
    assert (tmp_path / "link").is_symlink() and (tmp_path / "target" / "metrics.json").exists()

    out = tmp_path / "baseline"
    write_stage(out, "baseline", ["scores.jsonl"])
    killed = tmp_path / f".baseline.baseline-{os.getpid()}-old"
    killed.mkdir()
    (killed / "scores.jsonl").write_text("x")
    with stage_output(out, "baseline") as work:
        (work / "scores.jsonl").write_text("")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["baseline", "here", "link", "target"]


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs a non-root POSIX user")
def test_an_out_that_cant_be_written_is_refused(tmp_path):
    (tmp_path / "locked").mkdir(mode=0o555)
    try:
        with pytest.raises(StageError, match="choose an --out you can write"):
            with stage_output(tmp_path / "locked" / "baseline", "baseline"):
                pass
    finally:
        (tmp_path / "locked").chmod(0o755)


def test_a_bad_jsonl_line_names_its_file_and_line(tmp_path):
    path = tmp_path / "cells.jsonl"
    path.write_text('{"page": "a"}\n\n{"page": \n')
    with pytest.raises(StageError, match="cells.jsonl:3"):
        read_jsonl(path)


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_the_commit_is_the_pipelines_whatever_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    repo = Path(__file__).resolve().parent
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()
    monkeypatch.chdir(tmp_path)
    commit = git_commit()
    assert commit is not None and commit.removesuffix("-dirty") == head
