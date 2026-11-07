"""Draw, once, which of hwg's training writers train holds out: calibration writers and tuning folds.

Reads only hwg's train/crops.jsonl (writers and labels; no crop). Run it once, from a clean checkout
after the seed in heldout_rule.toml, this code and its tests are committed; it records that commit
and refuses to overwrite heldout.json, which every run of train reads. heldout.json also keeps each
GoBo writer's real strikes, from which a test draws it again.

    uv run --project src/pipeline/train python -m src.pipeline.train.draw --in data/hwg
"""

import argparse
import json
import logging
import random
import sys
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

from ..common import StageError, git_commit, read_jsonl, require_upstream, sha256_file
from ..hwg.data import writer_key

log = logging.getLogger("pipeline.train.draw")

HERE = Path(__file__).resolve().parent
RULE = HERE / "heldout_rule.toml"
HELDOUT = HERE / "heldout.json"
SPLIT = HERE.parent / "hwg" / "split.json"


def load_rule(path: Path) -> dict[str, Any]:
    rule = tomllib.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rule.get("seed"), int):
        raise StageError(f"{path} sets no seed; Niles picks one and commits it before the draw")
    if rule["gobo"]["calibration"] != rule["gobo"]["strata"]:
        raise StageError("each GoBo stratum gives one writer to calibration")
    return rule


def real_strikes(rows: list[dict[str, Any]], train: list[str]) -> dict[str, int]:
    """Each GoBo training writer's real (collected) strikes, the draw's strata."""
    real = Counter(r["writer"] for r in rows if r["source"] == "gobo" and r["label"] == "struck")
    return {w: real[w] for w in sorted(train, key=writer_key) if w.startswith("gobo-")}


def strata(gobo: list[str], real: dict[str, int], n: int) -> list[list[str]]:
    """GoBo's writers sorted by their real strikes into n blocks, as near equal in size as they go:
    the draw's strata, refused if one holds fewer than 2."""
    ordered = sorted(gobo, key=lambda w: (real[w], writer_key(w)))
    blocks = [ordered[len(ordered) * i // n : len(ordered) * (i + 1) // n] for i in range(n)]
    if short := [b for b in blocks if len(b) < 2]:
        raise StageError(f"{n} strata leave a block of {len(short[0])} GoBo writers")
    return blocks


def assign(real: dict[str, int], train: list[str], rule: dict[str, Any]) -> dict[str, Any]:
    """Calibration writers and folds from split.json's training writers. GoBo's are sorted by their
    real strikes into strata; each stratum, shuffled, gives its first writer to calibration and
    deals the rest, in stratum order, round-robin to folds 0, 1, 2, ...; written's, shuffled, give
    the first to calibration and deal the rest from fold 0."""
    rng = random.Random(rule["seed"])
    folds: list[list[str]] = [[] for _ in range(rule["folds"])]
    calibration: list[str] = []

    gobo = sorted((w for w in train if w.startswith("gobo-")), key=writer_key)
    rest = []
    for block in strata(gobo, real, rule["gobo"]["strata"]):
        rng.shuffle(block)
        calibration.append(block[0])
        rest.extend(block[1:])
    for i, w in enumerate(rest):
        folds[i % len(folds)].append(w)

    written = sorted((w for w in train if w.startswith("written-")), key=writer_key)
    rng.shuffle(written)
    cut = rule["written"]["calibration"]
    calibration.extend(written[:cut])
    for i, w in enumerate(written[cut:]):
        folds[i % len(folds)].append(w)
    return {
        "calibration": sorted(calibration, key=writer_key),
        "folds": [sorted(f, key=writer_key) for f in folds],
    }


def run(hwg_dir: Path, rule_path: Path = RULE, heldout_path: Path = HELDOUT) -> dict[str, Any]:
    if heldout_path.exists():
        raise StageError(f"{heldout_path} exists; the held-out writers are drawn once")
    commit = git_commit()
    if commit is None or commit.endswith("-dirty"):
        raise StageError("draw from a clean checkout, after the rule and this code are committed")
    rule = load_rule(rule_path)
    hwg = require_upstream(hwg_dir, "hwg")
    split_sha = sha256_file(SPLIT)
    if (hwg.get("params") or {}).get("split_sha256") != split_sha:
        raise StageError(f"{hwg_dir} was not split by {SPLIT}; rebuild hwg")
    crops = hwg_dir / "train" / "crops.jsonl"
    if sha256_file(crops) != (hwg.get("outputs") or {}).get("train/crops.jsonl"):
        raise StageError(f"{crops} is not the one its manifest records; rerun hwg")
    train = json.loads(SPLIT.read_text(encoding="utf-8"))["writers"]["train"]
    real = real_strikes(read_jsonl(crops), train)
    heldout: dict[str, Any] = {
        "commit": commit,
        "rule_sha256": sha256_file(rule_path),
        "split_sha256": split_sha,
        "rule": rule,
        "gobo_real_strikes": real,
        "writers": assign(real, train, rule),
    }
    heldout_path.write_text(json.dumps(heldout, indent=2) + "\n", encoding="utf-8")
    writers = heldout["writers"]
    log.info(
        "%s: %d calibration writers, folds of %s",
        heldout_path,
        len(writers["calibration"]),
        "/".join(str(len(f)) for f in writers["folds"]),
    )
    return heldout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--in", dest="in_dir", type=Path, required=True, help="hwg's output")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        run(args.in_dir)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
