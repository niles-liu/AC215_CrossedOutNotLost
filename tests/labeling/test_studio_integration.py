"""Integration tests for the Label Studio client, running against a live instance.

Run with:  LABEL_STUDIO_USER_TOKEN=... uv run pytest tests/labeling/test_studio_integration.py -m integration

Requires Label Studio at localhost:8080 (docker compose --profile labeling up).
"""

import os
from pathlib import Path

import pytest

from src.labeling.labels import parse_export, summarize
from src.labeling.studio import Studio, StudioError

pytestmark = pytest.mark.integration

URL = "http://localhost:8080"
CONFIG = (Path(__file__).resolve().parents[2] / "src/labeling/configs/z0-cells.xml").read_text()

VERDICT_RESULT = {
    "from_name": "verdict",
    "to_name": "cell",
    "type": "choices",
    "value": {"choices": ["Struck"]},
}
LOOKALIKE_RESULT = {
    "from_name": "lookalike",
    "to_name": "cell",
    "type": "choices",
    "value": {"choices": ["Printed ruling", "Cell border"]},
}


def _token() -> str:
    t = os.environ.get("LABEL_STUDIO_TOKEN") or os.environ.get("LABEL_STUDIO_USER_TOKEN")
    if not t:
        pytest.skip("no LABEL_STUDIO_TOKEN or LABEL_STUDIO_USER_TOKEN set")
    return t


@pytest.fixture(scope="module")
def ls():
    try:
        s = Studio(URL, _token())
        s.project("__probe__")
        return s
    except StudioError:
        pytest.skip("Label Studio not reachable at localhost:8080")


@pytest.fixture()
def test_project(ls):
    """Create an ephemeral project and tear it down after the test."""
    pid = ls.create_project("__test_integration__", CONFIG)
    yield pid
    ls.delete_project(pid)


SAMPLE_TASKS = [
    {"data": {"image": "gs://bucket/crops/page/cell-a.png", "cell": "cell-a"}},
    {"data": {"image": "gs://bucket/crops/page/cell-b.png", "cell": "cell-b"}},
    {"data": {"image": "gs://bucket/crops/page/cell-c.png", "cell": "cell-c"}},
]


# -- connection and auth --


def test_legacy_token_auth(ls):
    assert ls.auth.startswith("Token ")


def test_connection_refused_raises():
    s = Studio("http://localhost:19999", "fake-token")
    with pytest.raises(StudioError, match="can't reach"):
        s.project("anything")


# -- project CRUD --


def test_create_and_lookup_project(ls, test_project):
    found = ls.project("__test_integration__")
    assert found is not None
    assert found["id"] == test_project


def test_lookup_missing_project_returns_none(ls):
    assert ls.project("__nonexistent_project_xyzzy__") is None


# -- task import --


def test_import_tasks_returns_count(ls, test_project):
    n = ls.import_tasks(test_project, SAMPLE_TASKS)
    assert n == 3


def test_tasks_list_matches_import(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS)
    tasks = ls.tasks(test_project)
    cells = sorted(t["data"]["cell"] for t in tasks)
    assert cells == ["cell-a", "cell-b", "cell-c"]


def test_import_preserves_task_data(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS)
    tasks = ls.tasks(test_project)
    by_cell = {t["data"]["cell"]: t for t in tasks}
    assert by_cell["cell-a"]["data"]["image"] == "gs://bucket/crops/page/cell-a.png"


# -- annotation creation and export --


def test_annotate_creates_annotation(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS[:1])
    tasks = ls.tasks(test_project)
    tid = tasks[0]["id"]
    aid = ls.annotate(tid, [VERDICT_RESULT])
    assert isinstance(aid, int)


def test_annotate_with_verdict_and_lookalike(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS[:1])
    tasks = ls.tasks(test_project)
    tid = tasks[0]["id"]
    aid = ls.annotate(tid, [VERDICT_RESULT, LOOKALIKE_RESULT])
    assert isinstance(aid, int)


def test_export_returns_only_annotated_tasks(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS)
    tasks = ls.tasks(test_project)
    ls.annotate(tasks[0]["id"], [VERDICT_RESULT])
    export = ls.export(test_project)
    assert len(export) == 1
    assert export[0]["data"]["cell"] == tasks[0]["data"]["cell"]


def test_export_annotation_structure(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS[:1])
    tasks = ls.tasks(test_project)
    ls.annotate(tasks[0]["id"], [VERDICT_RESULT, LOOKALIKE_RESULT])
    export = ls.export(test_project)
    ann = export[0]["annotations"][0]
    results = {r["from_name"]: r for r in ann["result"]}
    assert results["verdict"]["value"]["choices"] == ["Struck"]
    assert sorted(results["lookalike"]["value"]["choices"]) == ["Cell border", "Printed ruling"]


def test_multiple_annotations_all_returned(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS[:1])
    tasks = ls.tasks(test_project)
    tid = tasks[0]["id"]
    ls.annotate(tid, [VERDICT_RESULT])
    second = {**VERDICT_RESULT, "value": {"choices": ["Not struck"]}}
    ls.annotate(tid, [second])
    export = ls.export(test_project)
    assert len(export[0]["annotations"]) == 2


# -- parse_export against real export data --


def test_parse_export_from_live_data(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS[:2])
    tasks = ls.tasks(test_project)
    ls.annotate(tasks[0]["id"], [VERDICT_RESULT, LOOKALIKE_RESULT])
    not_struck = {**VERDICT_RESULT, "value": {"choices": ["Not struck"]}}
    ls.annotate(tasks[1]["id"], [not_struck])
    export = ls.export(test_project)
    rows = parse_export(export)
    by_id = {r["id"]: r for r in rows}
    assert len(by_id) == 2
    assert by_id[tasks[0]["data"]["cell"]]["verdict"] == "Struck"
    assert by_id[tasks[0]["data"]["cell"]]["lookalike"] == ["Cell border", "Printed ruling"]
    assert by_id[tasks[1]["data"]["cell"]]["verdict"] == "Not struck"
    assert by_id[tasks[1]["data"]["cell"]]["lookalike"] == []


# -- full summary pipeline against real export --


def test_summary_pipeline_from_live_export(ls, test_project):
    ls.import_tasks(test_project, SAMPLE_TASKS)
    tasks = ls.tasks(test_project)

    ls.annotate(tasks[0]["id"], [VERDICT_RESULT])
    not_struck = {**VERDICT_RESULT, "value": {"choices": ["Not struck"]}}
    ls.annotate(tasks[1]["id"], [not_struck])

    export = ls.export(test_project)
    rows = parse_export(export)

    key = {
        "n_unflagged": 10,
        "cells": {
            tasks[0]["data"]["cell"]: "flag",
            tasks[1]["data"]["cell"]: "random",
            tasks[2]["data"]["cell"]: "random",
        },
    }
    s = summarize(rows, key)
    assert s["flag"]["labelled"] == 1
    assert s["flag"]["Struck"] == 1
    assert s["random"]["labelled"] == 1
    assert s["random"]["Not struck"] == 1
    assert s["precision"] == 1.0
    assert s["unflagged_struck_share"] == 0.0


# -- setup refusal --


def test_setup_refuses_duplicate_project(ls, test_project):
    from src.labeling.__main__ import cmd_setup

    class FakeArgs:
        title = "__test_integration__"
        config = Path(__file__).resolve().parents[2] / "src/labeling/configs/z0-cells.xml"
        tasks = None
        storage = "preprocess/crops"
        gcs_bucket = None
        gcs_credentials = "../secrets/label-studio-sa.json"

    os.environ.setdefault("LABEL_STUDIO_USER_TOKEN", _token())
    os.environ.setdefault("LABEL_STUDIO_URL", URL)
    with pytest.raises(SystemExit, match="already exists"):
        cmd_setup(FakeArgs())


# -- delete --


def test_delete_project(ls):
    pid = ls.create_project("__test_delete__", CONFIG)
    ls.delete_project(pid)
    assert ls.project("__test_delete__") is None
