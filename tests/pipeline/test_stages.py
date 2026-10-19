import json

import pytest
from PIL import Image, ImageDraw, ImageFont

from src.pipeline.baseline import __main__ as baseline
from src.pipeline.evaluate import __main__ as evaluate
from src.pipeline.preprocess import __main__ as preprocess
from src.pipeline.common import read_jsonl, sha256_file

pytest.importorskip("pdf_strikethrough")

STEM = "Synthetic-1946-01_1"
DATA_VERSION = "test:synthetic-v1"
READINGS = ["68", "70", "72", "66"]
STRUCK = 1


def make_ingest(root):
    """One synthetic logbook page in the ingest layout: a split dry-bulb header, a column-number
    row, and four hourly readings, the second struck through."""
    uos = root / "uos"
    (uos / "pages").mkdir(parents=True)
    page = Image.new("L", (1600, 1400), 235)
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=56)
    cells = [
        {"box": [400, 100, 600, 300], "text": "AT. THER."},
        {"box": [600, 100, 760, 300], "text": "AIR,"},
        {"box": [760, 100, 920, 300], "text": "DRY BULB"},
        {"box": [920, 100, 1240, 300], "text": "WET BULB"},
        {"box": [400, 300, 600, 380], "text": "10"},
        {"box": [600, 300, 920, 380], "text": "11"},
        {"box": [920, 300, 1240, 380], "text": "12"},
    ]
    for i, value in enumerate(READINGS):
        y = 380 + 160 * i
        cells.append({"box": [600, y, 920, y + 160], "text": value})
        cells.append({"box": [920, y, 1240, y + 160], "text": str(int(value) - 3)})
        draw.text((700, y + 40), value, fill=20, font=font)
        if i == STRUCK:
            draw.line([(690, y + 75), (800, y + 75)], fill=10, width=7)
    page.save(uos / "pages" / f"{STEM}.jpg", quality=95)
    with open(uos / "cells.jsonl", "w") as f:
        for c in cells:
            f.write(json.dumps({"page": STEM, **c}) + "\n")
    (root / "manifest.json").write_text(
        json.dumps({"stage": "ingest", "data_version": DATA_VERSION})
    )


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("pipeline")
    make_ingest(root / "ingest")
    for stage, src, dst in (
        (preprocess, "ingest", "preprocess"),
        (baseline, "preprocess", "baseline"),
        (evaluate, "baseline", "evaluate"),
    ):
        assert stage.main(["--in", str(root / src), "--out", str(root / dst)]) == 0
    return root


def test_preprocess_cuts_the_readings_and_not_the_column_number(run):
    crops = read_jsonl(run / "preprocess" / "crops.jsonl")
    assert [c["text"] for c in crops] == READINGS
    assert all((run / "preprocess" / "crops" / STEM / f"{c['id']}.png").exists() for c in crops)
    assert crops[0]["scale"] == pytest.approx(40 / 160)


def test_the_struck_reading_scores_above_every_clean_one(run):
    scores = {s["id"]: s["p"] for s in read_jsonl(run / "baseline" / "scores.jsonl")}
    struck = scores[f"{STEM}-r{STRUCK:02d}"]
    clean = [p for cell_id, p in scores.items() if cell_id != f"{STEM}-r{STRUCK:02d}"]
    assert struck > max(clean)


def test_each_manifest_names_the_previous_stages_files_by_sha256(run):
    pre = json.loads((run / "preprocess" / "manifest.json").read_text())
    base = json.loads((run / "baseline" / "manifest.json").read_text())
    ev = json.loads((run / "evaluate" / "manifest.json").read_text())
    assert pre["inputs"]["uos/cells.jsonl"] == sha256_file(run / "ingest" / "uos" / "cells.jsonl")
    assert base["inputs"]["crops.jsonl"] == sha256_file(run / "preprocess" / "crops.jsonl")
    assert ev["inputs"]["scores.jsonl"] == sha256_file(run / "baseline" / "scores.jsonl")
    assert {m["data_version"] for m in (pre, base, ev)} == {DATA_VERSION}
    assert base["model_sha256"].startswith("fac2c51b")
    assert base["upstream"]["params"]["target_cell_px"] == 40


def test_evaluate_writes_the_metrics_and_the_experiment_log(run):
    metrics = json.loads((run / "evaluate" / "metrics.json").read_text())
    assert metrics["n_cells"] == len(READINGS)
    assert metrics["per_page"][STEM]["cells"] == len(READINGS)
    log = (run / "evaluate" / "log.md").read_text()
    assert DATA_VERSION in log and "pdf-strikethrough-detect 0.12.1" in log
