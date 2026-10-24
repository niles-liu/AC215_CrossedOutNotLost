"""Label Studio tasks for Z0's audit (experiments/2026-10-18-z0-uos.md, next iteration 3).

Every cell Z0 flagged, plus a seeded random sample of the cells it didn't, shuffled together. A
task holds only the crop's URL and the cell's id, so neither the labeller nor Label Studio's data
table can tell a flag from a sampled cell; which is which goes to a key file beside the tasks.
"""

import random
from typing import Any

# Label Studio serves the files under LOCAL_FILES_DOCUMENT_ROOT at this path; docker-compose.yml
# mounts the pipeline's data folder there.
LOCAL_FILES = "/data/local-files/?d="
SEED = 20261023
N_RANDOM = 100


def z0_sample(scores: list[dict[str, Any]], n_random: int, seed: int) -> list[tuple[str, str]]:
    """(cell id, "flag" or "random") for every struck verdict and n_random of the other cells,
    shuffled with the seed. Random cells come from the unflagged ones only, so the flags give
    precision and the sample the share of strikes Z0 missed."""
    flags = sorted(s["id"] for s in scores if s["verdict"] == "struck")
    rest = sorted(s["id"] for s in scores if s["verdict"] != "struck")
    if n_random > len(rest):
        raise ValueError(f"asked for {n_random} random cells, but only {len(rest)} are unflagged")
    rng = random.Random(seed)
    pairs = [(c, "flag") for c in flags] + [(c, "random") for c in rng.sample(rest, n_random)]
    rng.shuffle(pairs)
    return pairs


def z0_tasks(
    pairs: list[tuple[str, str]],
    crops: dict[str, dict[str, Any]],
    stage: str = "preprocess",
    gcs_bucket: str | None = None,
) -> list[dict[str, Any]]:
    """One task per cell: the URL of the crop the CNN scored, and the cell's id."""
    if gcs_bucket:
        prefix = f"gs://{gcs_bucket}/{stage}/crops"
    else:
        prefix = f"{LOCAL_FILES}{stage}/crops"
    return [
        {"data": {"image": f"{prefix}/{crops[c]['page']}/{c}.png", "cell": c}} for c, _ in pairs
    ]
