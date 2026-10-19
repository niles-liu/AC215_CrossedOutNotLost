"""Summarize Z0's scores: the histogram, whether they saturate, and what the shipped band flags.

Reads  <in>/scores.jsonl and <in>/manifest.json (the baseline stage's output).
Writes <out>/metrics.json, <out>/hist.png, <out>/log.md (the run's experiment log, to fill in
and commit under experiments/) and <out>/manifest.json.
"""

import json
import logging
import sys
from pathlib import Path
from typing import Any

from ..common import read_jsonl, read_manifest, stage_args, write_manifest
from .metrics import SATURATED, per_page, summarize

log = logging.getLogger("pipeline.evaluate")


def plot(ps: list[float], p_lo: float, p_hi: float, path: Path) -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        log.warning("matplotlib is not installed; no histogram")
        return False
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.hist(ps, bins=50, range=(0, 1), color="#495057")
    for x in (p_lo, p_hi):
        ax.axvline(x, color="#e03131", linestyle="--", linewidth=1)
    ax.set_yscale("log")
    ax.set_xlabel("StrikeNet score (shipped)")
    ax.set_ylabel("dry-bulb cells")
    ax.set_title(f"Z0 on logbook dry-bulb cells (n = {len(ps)}); dashed: shipped band")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return True


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def write_log(path: Path, summary: dict[str, Any], baseline: dict[str, Any]) -> None:
    pre = baseline.get("upstream") or {}
    pre_params = pre.get("params") or {}
    meta = baseline.get("model_meta") or {}
    params = baseline["params"]
    q = summary["quantiles"]
    lines = [
        "# Z0: the shipped strike CNN on logbook dry-bulb cells",
        "",
        f"- **Run:** {baseline.get('created')}, code `{baseline.get('git_commit')}`",
        f"- **Data:** `{baseline.get('data_version')}`; {summary['n_cells']} dry-bulb cells",
        f"- **Model:** pdf-strikethrough-detect {baseline.get('package')}, StrikeNet "
        f"{meta.get('version')} (sha256 `{str(baseline.get('model_sha256'))[:12]}…`), shipped "
        f"band {params['p_lo']}–{params['p_hi']}, untuned",
        f"- **Preprocess:** median cell rescaled to {pre_params.get('target_cell_px')} px, boxes "
        f"inset {pre_params.get('inset_px')} px, header `{pre_params.get('header_pattern')}`",
        "",
        "## Results",
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Cells scored | {summary['n_scored']} of {summary['n_cells']} "
        f"({summary['n_unscorable']} too small to crop) |",
        f"| Saturated, score ≥ {SATURATED} | {pct(summary['share_saturated_high'])} |",
        f"| Saturated, score ≤ {round(1 - SATURATED, 3)} | {pct(summary['share_saturated_low'])} |",
        f"| Flagged as struck, ≥ {params['p_hi']} | {pct(summary['share_struck'])} "
        f"({summary['n_struck']} cells) |",
        f"| Unsure, between the band's ends | {pct(summary['share_unsure'])} |",
        f"| Clear, ≤ {params['p_lo']} | {pct(summary['share_clean'])} |",
        f"| Score quartiles | {q['0.25']} · {q['0.5']} · {q['0.75']} |",
        "",
        "![Score histogram](hist.png)",
        "",
        "## Reading and next step",
        "",
        "_Write what the result means and the next iteration here before committing this log._",
        "",
    ]
    path.write_text("\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    args = stage_args(__doc__ or "", argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    baseline = read_manifest(args.in_dir)
    if baseline is None:
        log.error("%s has no manifest.json; run the baseline stage first", args.in_dir)
        return 1
    p_lo, p_hi = baseline["params"]["p_lo"], baseline["params"]["p_hi"]
    scores_path = args.in_dir / "scores.jsonl"
    scores = read_jsonl(scores_path)
    ps = [s["p"] for s in scores]

    summary = summarize(ps, p_lo, p_hi)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    metrics = {**summary, "per_page": per_page(scores, p_hi)}
    (args.out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    plot([p for p in ps if p is not None], p_lo, p_hi, args.out_dir / "hist.png")
    write_log(args.out_dir / "log.md", summary, baseline)
    write_manifest(
        args.in_dir,
        args.out_dir,
        "evaluate",
        [scores_path, args.in_dir / "manifest.json"],
        {"saturated": SATURATED, "p_lo": p_lo, "p_hi": p_hi},
        package=baseline.get("package"),
        model_sha256=baseline.get("model_sha256"),
    )
    log.info(
        "%d cells: %s flagged, %s saturated high",
        summary["n_cells"],
        pct(summary["share_struck"]),
        pct(summary["share_saturated_high"]),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
