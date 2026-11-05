"""Print crops for train to learn from: G0's generator with Niles's training seed, built as printed is.

The fine-tune's decision record (experiments/2026-11-04-fine-tune-decisions.md): train on printed
crops once the printed check shows print getting worse, and then from a seed other than the check's.
This builds pages to G0-test's quotas (2.5 times the check's) from seed 20261106 with the generator
and cut printed uses, into the same layout: <out>/crops.jsonl beside <out>/crops/, and
<out>/manifest.json, which records the digest of the check's crops it left out. PREREG allows the
generator with any seed but G0's own.
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

from ..common import StageError, stage_output
from ..printed import __main__ as printed

log = logging.getLogger("pipeline.printtrain")

SEED = 20261106  # Niles's


def run(out: Path) -> dict[str, Any]:
    printed.refuse_g0_seeds(SEED)
    if SEED == printed.SEED:
        raise StageError(f"seed {SEED} is the printed check's; training never sees its pages")
    # A running head or a page number cuts the same pixels under any seed: never train on the check's
    check = printed.pixel_hashes(printed.SEED, "dev", out)
    # Any split but "dev" takes G0-test's full quotas; "train" also names the pages so.
    return printed.build(out, "printtrain", SEED, "train", "G0-test", exclude=check)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--out", dest="out_dir", type=Path, required=True, help="output directory")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        with stage_output(args.out_dir, "printtrain") as out:
            run(out)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
