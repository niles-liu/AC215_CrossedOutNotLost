"""Draw HWG's split once: which writers train, which validate, and which are set aside as G3's test.

Reads only the zip's gt.csv files. Run it once, after the seed in split_rule.toml is committed; it
refuses to overwrite split.json, which every run of the stage reads.

    uv run python -m src.pipeline.hwg.draw --zip /path/to/Struck-Through4ZENODO_2-0.zip.zip
"""

import argparse
import json
import logging
import random
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from ..common import StageError
from . import data

log = logging.getLogger("pipeline.hwg.draw")


def _count(what: str, writers: list[str], rule: dict[str, int]) -> None:
    total = rule["train"] + rule["val"] + rule["test"]
    if len(writers) != total:
        raise StageError(f"{len(writers)} {what} writers, but the rule splits {total}")


def assign(rows: list[data.Row], rule: dict[str, Any]) -> dict[str, list[str]]:
    rng = random.Random(rule["seed"])
    parts: dict[str, list[str]] = {p: [] for p in data.PARTS}

    gobo = rule["gobo"]
    if not gobo["val"] == gobo["test"] == gobo["strata"]:
        raise StageError("each GoBo stratum gives one writer to val and one to test")
    writers = sorted(
        {r.writer for r in rows if r.source in ("synthetic", "gobo") and r.writer},
        key=data.writer_key,
    )
    _count("GoBo", writers, gobo)
    real = Counter(r.writer for r in rows if r.source == "gobo" and r.label == "struck")
    ordered = sorted(writers, key=lambda w: (real[w], data.writer_key(w)))
    n = gobo["strata"]
    for i in range(n):
        block = ordered[len(ordered) * i // n : len(ordered) * (i + 1) // n]
        if len(block) < 2:
            raise StageError(f"{n} strata leave a block of {len(block)} GoBo writers")
        rng.shuffle(block)
        parts["val"].append(block[0])
        parts["test"].append(block[1])
        parts["train"].extend(block[2:])

    written = rule["written"]
    writers = sorted(
        {r.writer for r in rows if r.source == "written" and r.writer}, key=data.writer_key
    )
    _count("written", writers, written)
    rng.shuffle(writers)
    cut = written["val"] + written["test"]
    parts["val"].extend(writers[: written["val"]])
    parts["test"].extend(writers[written["val"] : cut])
    parts["train"].extend(writers[cut:])

    parts["test"].append("asap")
    return {p: sorted(ws, key=data.writer_key) for p, ws in parts.items()}


def run(zip_path: Path, rule_path: Path | None = None, split_path: Path | None = None) -> dict:
    rule_path = rule_path or data.RULE
    split_path = split_path or data.SPLIT
    if split_path.exists():
        raise StageError(f"{split_path} exists; the split is drawn once and never redrawn")
    rule = data.load_rule(rule_path)
    data.check_md5(zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        rows = data.read_rows(zf)
    writers = assign(rows, rule)
    split = {
        "dataset": f"zenodo:{data.ZENODO_DOI} md5:{data.EXPECTED_MD5}",
        "rule": rule,
        "writers": writers,
    }
    split_path.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
    log.info(
        "%s: %s",
        split_path,
        ", ".join(f"{len(ws)} {p} writers" for p, ws in writers.items()),
    )
    return split


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--zip", dest="zip_path", type=Path, required=True, help="the HWG zip")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        run(args.zip_path)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
