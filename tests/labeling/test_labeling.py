import json

import pytest

from src.labeling.__main__ import main
from src.labeling.labels import parse_export, summarize, wilson
from src.labeling.tasks import LOCAL_FILES, z0_sample, z0_tasks


def scores(n_flags: int, n_rest: int) -> list[dict]:
    rows = [
        {"id": f"p-r{i:02d}", "page": "p", "p": 0.99, "verdict": "struck"} for i in range(n_flags)
    ]
    rows += [
        {"id": f"q-r{i:02d}", "page": "q", "p": 0.01, "verdict": "clean" if i % 3 else "unsure"}
        for i in range(n_rest)
    ]
    return rows


def test_every_flag_and_the_asked_number_of_unflagged_cells_are_sampled():
    pairs = z0_sample(scores(4, 30), n_random=10, seed=1)
    kinds = [k for _, k in pairs]
    assert kinds.count("flag") == 4 and kinds.count("random") == 10
    assert {c for c, k in pairs if k == "flag"} == {f"p-r{i:02d}" for i in range(4)}
    assert all(c.startswith("q-") for c, k in pairs if k == "random")


def test_the_sample_is_fixed_by_its_seed_and_mixes_flags_in():
    a, b = z0_sample(scores(4, 30), 10, seed=7), z0_sample(scores(4, 30), 10, seed=7)
    assert a == b
    assert z0_sample(scores(4, 30), 10, seed=8) != a
    assert [k for _, k in a] != sorted(k for _, k in a)


def test_asking_for_more_random_cells_than_exist_is_refused():
    with pytest.raises(ValueError, match="only 3 are unflagged"):
        z0_sample(scores(2, 3), n_random=4, seed=1)


def test_a_task_carries_only_its_crop_and_id():
    pairs = z0_sample(scores(1, 5), 2, seed=1)
    crops = {c: {"page": c.split("-")[0]} for c, _ in pairs}
    tasks = z0_tasks(pairs, crops)
    assert all(set(t["data"]) == {"image", "cell"} for t in tasks)
    t = tasks[0]["data"]
    assert t["image"] == f"{LOCAL_FILES}preprocess/crops/{crops[t['cell']]['page']}/{t['cell']}.png"


def test_gcs_tasks_use_gs_uri():
    pairs = z0_sample(scores(1, 5), 2, seed=1)
    crops = {c: {"page": c.split("-")[0]} for c, _ in pairs}
    tasks = z0_tasks(pairs, crops, gcs_bucket="my-bucket")
    t = tasks[0]["data"]
    assert t["image"].startswith("gs://my-bucket/preprocess/crops/")
    assert all(set(t["data"]) == {"image", "cell"} for t in tasks)


def annotation(cell: str, verdict: str | None, updated: str, cancelled=False, look=()) -> dict:
    result = (
        []
        if verdict is None
        else [
            {
                "from_name": "verdict",
                "to_name": "cell",
                "type": "choices",
                "value": {"choices": [verdict]},
            }
        ]
    )
    if look:
        result.append(
            {"from_name": "lookalike", "to_name": "cell", "type": "choices",
             "value": {"choices": list(look)}}
        )  # fmt: skip
    return {"result": result, "was_cancelled": cancelled, "completed_by": 1, "updated_at": updated}


def task(cell: str, *annotations: dict) -> dict:
    return {"data": {"image": "x", "cell": cell}, "annotations": list(annotations)}


def test_the_latest_annotation_that_was_not_skipped_is_the_label():
    export = [
        task("a", annotation("a", "Struck", "2026-10-24T10:00"), annotation("a", "Not struck", "2026-10-24T11:00")),
        task("b", annotation("b", "Struck", "2026-10-24T10:00"), annotation("b", "Not struck", "2026-10-24T12:00", cancelled=True)),
        task("c"),
        task("d", annotation("d", None, "2026-10-24T10:00")),
        task("e", annotation("e", "Not struck", "2026-10-24T10:00", look=["Printed ruling", "Cell border"])),
    ]  # fmt: skip
    rows = {r["id"]: r for r in parse_export(export)}
    assert set(rows) == {"a", "b", "e"}
    assert rows["a"]["verdict"] == "Not struck" and rows["b"]["verdict"] == "Struck"
    assert rows["e"]["lookalike"] == ["Cell border", "Printed ruling"]


def test_precision_and_the_missed_share_count_only_decided_cells():
    key = {"n_unflagged": 200, "cells": {"f1": "flag", "f2": "flag", "f3": "flag", "f4": "flag",
                                         "r1": "random", "r2": "random", "r3": "random"}}  # fmt: skip
    rows = [
        {"id": "f1", "verdict": "Struck"},
        {"id": "f2", "verdict": "Not struck"},
        {"id": "f3", "verdict": "Can't tell"},
        {"id": "r1", "verdict": "Struck"},
        {"id": "r2", "verdict": "Not struck"},
        {"id": "r3", "verdict": "Not struck"},
    ]
    s = summarize(rows, key)
    assert s["flag"] == {"labelled": 3, "of": 4, "Struck": 1, "Not struck": 1, "Can't tell": 1}
    assert s["precision"] == 0.5
    assert s["unflagged_struck_share"] == pytest.approx(1 / 3)
    assert s["unflagged_struck_estimate"] == pytest.approx(200 / 3)


def test_a_label_for_a_cell_outside_the_key_is_refused():
    with pytest.raises(ValueError, match="aren't in the key"):
        summarize([{"id": "zz", "verdict": "Struck"}], {"n_unflagged": 1, "cells": {"a": "flag"}})


def test_nothing_decided_gives_no_rate_and_the_widest_interval():
    s = summarize([], {"n_unflagged": 5, "cells": {"a": "flag", "b": "random"}})
    assert s["precision"] is None and s["precision_95"] == (0.0, 1.0)
    assert s["unflagged_struck_estimate"] is None


def test_the_wilson_interval_brackets_the_rate():
    lo, hi = wilson(1, 2)
    assert lo < 0.5 < hi
    assert wilson(0, 10)[0] == 0.0 and wilson(10, 10)[1] == 1.0


def test_tasks_and_key_are_written_from_a_run(tmp_path):
    base, pre, out = tmp_path / "baseline", tmp_path / "preprocess", tmp_path / "labels"
    base.mkdir()
    rows = scores(3, 12)
    (base / "scores.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (base / "manifest.json").write_text(json.dumps({"git_commit": "abc", "data_version": "v1"}))
    (pre / "crops").mkdir(parents=True)
    with open(pre / "crops.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps({"id": r["id"], "page": r["page"]}) + "\n")
            (pre / "crops" / r["page"]).mkdir(exist_ok=True)
            (pre / "crops" / r["page"] / f"{r['id']}.png").write_bytes(b"png")
    main(["z0-tasks", "--baseline", str(base), "--preprocess", str(pre), "--out", str(out),
          "--n-random", "5", "--seed", "3"])  # fmt: skip
    tasks = json.loads((out / "tasks.json").read_text())
    key = json.loads((out / "key.json").read_text())
    assert len(tasks) == 8 and key["n_unflagged"] == 12 and key["baseline"]["git_commit"] == "abc"
    assert sorted(key["cells"]) == sorted(t["data"]["cell"] for t in tasks)


def test_a_missing_crop_stops_the_tasks(tmp_path):
    base, pre = tmp_path / "baseline", tmp_path / "preprocess"
    base.mkdir()
    pre.mkdir()
    rows = scores(1, 2)
    (base / "scores.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (pre / "crops.jsonl").write_text(
        "".join(json.dumps({"id": r["id"], "page": r["page"]}) + "\n" for r in rows)
    )
    with pytest.raises(SystemExit, match="crops are missing"):
        main(["z0-tasks", "--baseline", str(base), "--preprocess", str(pre), "--out",
              str(tmp_path / "o"), "--n-random", "1"])  # fmt: skip
