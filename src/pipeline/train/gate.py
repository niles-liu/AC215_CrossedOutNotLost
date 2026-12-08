"""The gate after train: a fine-tuned model goes on only if it beats the shipped model.

Reads <in>/, train's output. metrics.json, the model and its meta must each be the file train's
manifest recorded, so the pair passed on is the pair that was scored: the meta holds the matched
thresholds the model was judged at. The model passes only when recipe 2's rule (`metrics.rule`,
experiments/2026-11-04-fine-tune-decisions.md) gives `beats: true` on all of the validation crops.
False, undecided (null, as after `--steps 0`, which trains nothing), or a run with `--limit`,
judged on a sample of them, is a rejection. Writes <out>/gate.json, the verdict with
each clause; on a pass <out>/model/, the model and its meta; and <out>/manifest.json. A rejection
exits 0, since it is the gate doing its job.

    python -m pipeline.train.gate --in /data/train --out /data/gate
"""

import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Any

from ..common import StageError, require_upstream, sha256_file, stage_args, stage_output
from ..common import write_manifest

log = logging.getLogger("pipeline.gate")

MODEL_FILES = ("strike_verdict_cnn.onnx", "strike_verdict_cnn.meta.json")


def verdict(metrics: dict[str, Any]) -> dict[str, Any]:
    """Whether the new model passes, why, and each clause of the rule with its counts."""
    rule = metrics["rule"]
    clauses = {name: c["holds"] for name, c in rule.items() if name != "beats"}
    trained = "new" in metrics["models"]
    limit = metrics["params"].get("limit")
    passed = trained and not limit and rule["beats"] is True
    if passed:
        reason = "it beats the shipped model on every clause"
    elif not trained:
        reason = "no model was trained (--steps 0): nothing to pass"
    elif limit:
        reason = f"run with --limit {limit}: judged on a sample of the validation crops"
    else:
        failing = [name for name, holds in clauses.items() if holds is False]
        untold = [name for name, holds in clauses.items() if holds is None]
        reason = "; ".join(
            [f"{name} does not hold" for name in failing]
            + [f"{name} could not be told" for name in untold]
        )
    return {
        "passed": passed,
        "reason": reason,
        "clauses": clauses,
        "thresholds": metrics["thresholds"]["judged"],
        "models": metrics["models"],
        "rule": rule,
    }


def run(in_dir: Path, out: Path) -> dict[str, Any]:
    recorded = require_upstream(in_dir, "train").get("outputs", {})
    names = ["metrics.json", *(n for n in MODEL_FILES if n in recorded)]
    for name in names:
        path = in_dir / name
        if not path.is_file() or sha256_file(path) != recorded.get(name):
            raise StageError(f"{path} is not the file train recorded; rerun train")
    result = verdict(json.loads((in_dir / "metrics.json").read_text(encoding="utf-8")))
    if result["passed"]:
        if set(MODEL_FILES) - set(names):
            raise StageError(f"{in_dir} has no model and meta to pass on; rerun train")
        (out / "model").mkdir()
        for name in MODEL_FILES:
            shutil.copyfile(in_dir / name, out / "model" / name)
    (out / "gate.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    write_manifest(
        in_dir,
        out,
        "gate",
        [in_dir / n for n in names],
        params={"rule": "recipe 2 (metrics.rule)"},
        passed=result["passed"],
    )
    return result


def main(argv: list[str] | None = None) -> int:
    args = stage_args((__doc__ or "").split("\n", 1)[0], argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        with stage_output(args.out_dir, "gate") as out:
            result = run(args.in_dir, out)
    except StageError as e:
        log.error("%s", e)
        return 2
    log.info("%s: %s", "passed" if result["passed"] else "rejected", result["reason"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
