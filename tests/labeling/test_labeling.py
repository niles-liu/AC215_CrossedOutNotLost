import json

import pytest
from PIL import Image

from src.labeling.__main__ import main
from src.labeling.labels import parse_export, summarize, wilson
from src.labeling.studio import StudioError
from src.labeling.tasks import (
    CONTEXT_WIDTH_PX,
    LOCAL_FILES,
    OUTLINE,
    context_box,
    context_image,
    z0_sample,
    z0_tasks,
)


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


def test_a_task_carries_only_its_images_and_id():
    pairs = z0_sample(scores(1, 5), 2, seed=1)
    crops = {c: {"page": c.split("-")[0]} for c, _ in pairs}
    tasks = z0_tasks(pairs, crops, f"{LOCAL_FILES}labels/z0/images")
    assert all(set(t["data"]) == {"image", "context", "cell"} for t in tasks)
    t = tasks[0]["data"]
    page = crops[t["cell"]]["page"]
    assert t["image"] == f"{LOCAL_FILES}labels/z0/images/crops/{page}/{t['cell']}.png"
    assert t["context"] == f"{LOCAL_FILES}labels/z0/images/context/{page}/{t['cell']}.jpg"


def test_gcs_tasks_use_gs_uri():
    pairs = z0_sample(scores(1, 5), 2, seed=1)
    crops = {c: {"page": c.split("-")[0]} for c, _ in pairs}
    tasks = z0_tasks(pairs, crops, "gs://my-bucket/z0-audit")
    t = tasks[0]["data"]
    assert t["image"].startswith("gs://my-bucket/z0-audit/crops/")
    assert t["context"].startswith("gs://my-bucket/z0-audit/context/")


def test_the_context_reaches_over_the_rows_around_the_cell():
    box = [100, 200, 140, 220]
    assert context_box(box, [100, 170, 140, 199], [100, 221, 140, 260]) == (60, 170, 180, 260)
    assert context_box(box, None, None) == (60, 180, 180, 240)


def test_the_context_image_veils_all_but_the_cell_and_outlines_it():
    scan = Image.new("L", (400, 300), 0)
    out = context_image(scan, [100, 100, 200, 150], (0, 50, 300, 200), scale=1.0)
    assert out.mode == "RGB" and out.width == CONTEXT_WIDTH_PX and out.height == 300
    k = CONTEXT_WIDTH_PX / 300
    assert out.getpixel((10, 10))[0] > 100
    assert out.getpixel((round(150 * k), round(75 * k))) == (0, 0, 0)
    assert out.getpixel((round(100 * k) - 2, round(75 * k))) == OUTLINE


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


def a_run(tmp_path, rows: list[dict], crops=True, scans=True) -> list[str]:
    """A baseline and preprocess run of rows, and the scans, under tmp_path; z0-tasks' inputs."""
    base, pre, pages = tmp_path / "baseline", tmp_path / "preprocess", tmp_path / "pages"
    for d in (base, pre, pages):
        d.mkdir()
    (base / "scores.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (base / "manifest.json").write_text(json.dumps({"git_commit": "abc", "data_version": "v1"}))
    with open(pre / "crops.jsonl", "w") as f:
        for r in rows:
            i = int(r["id"].split("-r")[1])
            box = [40, 20 + 30 * i, 80, 48 + 30 * i]
            f.write(json.dumps({"id": r["id"], "page": r["page"], "row": i, "box": box}) + "\n")
            if crops:
                (pre / "crops" / r["page"]).mkdir(parents=True, exist_ok=True)
                (pre / "crops" / r["page"] / f"{r['id']}.png").write_bytes(b"png")
    for page in {r["page"] for r in rows} if scans else ():
        Image.new("RGB", (160, 30 * len(rows) + 60), "white").save(pages / f"{page}.jpg")
    return ["z0-tasks", "--baseline", str(base), "--preprocess", str(pre), "--pages", str(pages),
            "--data-root", str(tmp_path), "--out", str(tmp_path / "labels" / "z0")]  # fmt: skip


def test_tasks_key_and_images_are_written_from_a_run(tmp_path):
    main(a_run(tmp_path, scores(3, 12)) + ["--n-random", "5", "--seed", "3"])
    out = tmp_path / "labels" / "z0"
    tasks = json.loads((out / "tasks.json").read_text())
    key = json.loads((out / "key.json").read_text())
    assert len(tasks) == 8 and key["n_unflagged"] == 12 and key["baseline"]["git_commit"] == "abc"
    assert sorted(key["cells"]) == sorted(t["data"]["cell"] for t in tasks)
    t = tasks[0]["data"]
    assert t["image"].startswith(f"{LOCAL_FILES}labels/z0/images/crops/")
    for url in (t["image"], t["context"]):
        assert (tmp_path / url.removeprefix(LOCAL_FILES)).is_file()
    assert len(list((out / "images" / "context").rglob("*.jpg"))) == 8


def test_all_takes_every_unflagged_cell(tmp_path):
    main(a_run(tmp_path, scores(3, 12)) + ["--all"])
    out = tmp_path / "labels" / "z0"
    key = json.loads((out / "key.json").read_text())
    assert len(key["cells"]) == 15 and key["n_random"] == key["n_unflagged"] == 12
    # q-r05's context runs from row 4's top to row 6's bottom: 120 x 88 px, drawn 600 wide.
    with Image.open(out / "images" / "context" / "q" / "q-r05.jpg") as im:
        assert im.size == (600, 440)


def test_a_rebuild_needs_force_and_clears_the_old_images(tmp_path):
    args = a_run(tmp_path, scores(1, 3)) + ["--all"]
    main(args)
    stale = tmp_path / "labels" / "z0" / "images" / "crops" / "old" / "old-r00.png"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"png")
    with pytest.raises(SystemExit, match="already holds a key.json"):
        main(args)
    main(args + ["--force"])
    assert not stale.exists()


def test_the_seed_is_drawn_fresh_for_each_build_and_kept_in_the_key(tmp_path):
    args = a_run(tmp_path, scores(2, 6)) + ["--all"]
    seeds = []
    for name in ("a", "b"):
        args[args.index("--out") + 1] = str(tmp_path / "labels" / name)
        main(args)
        seeds.append(json.loads((tmp_path / "labels" / name / "key.json").read_text())["seed"])
    assert seeds[0] != seeds[1]


def test_a_trailing_slash_on_the_prefix_is_dropped(tmp_path):
    main(
        a_run(tmp_path, scores(1, 2)) + ["--all", "--gcs-bucket", "b", "--gcs-prefix", "z0-audit/"]
    )
    tasks = json.loads((tmp_path / "labels" / "z0" / "tasks.json").read_text())
    assert tasks[0]["data"]["image"].startswith("gs://b/z0-audit/crops/")


def test_a_scan_preprocess_did_not_cut_stops_the_tasks(tmp_path):
    args = a_run(tmp_path, scores(1, 2)) + ["--all"]
    (tmp_path / "preprocess" / "manifest.json").write_text(
        json.dumps({"inputs": {"uos/pages/p.jpg": "0" * 64}})
    )
    with pytest.raises(SystemExit, match="aren't the ones preprocess cut"):
        main(args)


def test_the_data_root_defaults_to_data_dir(tmp_path, monkeypatch):
    args = a_run(tmp_path, scores(1, 2)) + ["--all"]
    i = args.index("--data-root")
    del args[i : i + 2]
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    main(args)
    tasks = json.loads((tmp_path / "labels" / "z0" / "tasks.json").read_text())
    assert tasks[0]["data"]["image"].startswith(f"{LOCAL_FILES}labels/z0/images/crops/")


def test_a_failed_setup_leaves_no_project(tmp_path, monkeypatch):
    calls = []

    class FakeStudio:
        url = "http://studio"

        def project(self, title):
            return None

        def create_project(self, title, config):
            calls.append("create")
            return 7

        def add_local_storage(self, project, path, title):
            raise StudioError("no such folder")

        def delete_project(self, project):
            calls.append(("delete", project))

    monkeypatch.setattr("src.labeling.__main__.studio", FakeStudio)
    tasks = tmp_path / "tasks.json"
    tasks.write_text("[]")
    with pytest.raises(SystemExit):
        main(["setup", "--title", "t", "--config", str(tasks), "--tasks", str(tasks),
              "--storage", "labels/z0/images"])  # fmt: skip
    assert calls == ["create", ("delete", 7)]


def test_local_tasks_outside_the_data_root_are_refused(tmp_path):
    args = a_run(tmp_path, scores(1, 2)) + ["--n-random", "1"]
    args[args.index("--data-root") + 1] = str(tmp_path / "elsewhere")
    with pytest.raises(SystemExit, match="must be under --data-root"):
        main(args)


def test_a_missing_crop_stops_the_tasks(tmp_path):
    with pytest.raises(SystemExit, match="crops are missing"):
        main(a_run(tmp_path, scores(1, 2), crops=False) + ["--n-random", "1"])


def test_a_missing_scan_stops_the_tasks(tmp_path):
    with pytest.raises(SystemExit, match="scans are missing"):
        main(a_run(tmp_path, scores(1, 2), scans=False) + ["--n-random", "1"])
