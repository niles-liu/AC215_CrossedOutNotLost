"""Read a Label Studio export of Z0's audit, and score Z0 against it."""

import math
from typing import Any

VERDICTS = ("Struck", "Not struck", "Can't tell")


def parse_export(export: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per labelled task: the cell's id, its verdict and look-alikes, from its latest
    annotation that wasn't skipped. Tasks with none are left out."""
    rows = []
    for task in export:
        done = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if not done:
            continue
        last = max(done, key=lambda a: a.get("updated_at") or a.get("created_at") or "")
        picked = {
            r["from_name"]: r["value"].get("choices", [])
            for r in last.get("result", [])
            if r.get("type") == "choices"
        }
        verdict = (picked.get("verdict") or [None])[0]
        if verdict is None:
            continue
        rows.append(
            {
                "id": task["data"]["cell"],
                "verdict": verdict,
                "lookalike": sorted(picked.get("lookalike", [])),
                "annotator": last.get("completed_by"),
            }
        )
    return rows


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """The Wilson score interval for k of n, 95% by default."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def summarize(rows: list[dict[str, Any]], key: dict[str, Any]) -> dict[str, Any]:
    """Z0's precision on its flags and the share of struck cells among those it didn't flag, each
    with its interval, counting only cells labelled Struck or Not struck."""
    kind = key["cells"]
    unknown = sorted(r["id"] for r in rows if r["id"] not in kind)
    if unknown:
        raise ValueError(f"{len(unknown)} labelled cells aren't in the key, e.g. {unknown[0]}")
    out: dict[str, Any] = {}
    for k in ("flag", "random"):
        mine = [r for r in rows if kind[r["id"]] == k]
        out[k] = {
            "labelled": len(mine),
            "of": sum(v == k for v in kind.values()),
            **{v: sum(r["verdict"] == v for r in mine) for v in VERDICTS},
        }
    f, r = out["flag"], out["random"]
    f_n, r_n = f["Struck"] + f["Not struck"], r["Struck"] + r["Not struck"]
    missed = r["Struck"] / r_n if r_n else None
    return {
        **out,
        "precision": f["Struck"] / f_n if f_n else None,
        "precision_95": wilson(f["Struck"], f_n),
        "unflagged_struck_share": missed,
        "unflagged_struck_share_95": wilson(r["Struck"], r_n),
        "unflagged_struck_estimate": None if missed is None else missed * key["n_unflagged"],
    }
