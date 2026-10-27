"""Label Studio for the project's hand labels. See src/labeling/README.md.

    python -m src.labeling z0-tasks --baseline data/baseline --preprocess data/preprocess \
        --pages data/ingest/uos/pages --all --out data/labels/z0
    python -m src.labeling setup --title "Z0 audit" --config src/labeling/configs/z0-cells.xml \
        --tasks data/labels/z0/tasks.json --storage labels/z0/images
    python -m src.labeling export --title "Z0 audit" --out data/labels/z0/export.json
    python -m src.labeling z0-summary --labels data/labels/z0

The Label Studio calls read LABEL_STUDIO_URL (default http://localhost:8080) and
LABEL_STUDIO_TOKEN, else LABEL_STUDIO_USER_TOKEN, from the environment.
"""

import argparse
import json
import os
import secrets
import shutil
import sys
from pathlib import Path
from typing import Any

from PIL import Image

from ..pipeline.common import read_jsonl, read_manifest, sha256_file, write_jsonl
from .labels import parse_export, summarize
from .studio import Studio, StudioError
from .tasks import LOCAL_FILES, N_RANDOM, context_box, context_image, z0_sample, z0_tasks

# The UoS scans run to 162 Mpx, past Pillow's guard, as in the preprocess stage.
Image.MAX_IMAGE_PIXELS = 400_000_000

# Where docker-compose.yml mounts the data folder inside the Label Studio container.
DOCUMENT_ROOT = "/label-studio/files"


def studio() -> Studio:
    token = os.environ.get("LABEL_STUDIO_TOKEN") or os.environ.get("LABEL_STUDIO_USER_TOKEN")
    if not token:
        raise StudioError(
            "set LABEL_STUDIO_TOKEN, or LABEL_STUDIO_USER_TOKEN before Label Studio's first start"
        )
    return Studio(os.environ.get("LABEL_STUDIO_URL", "http://localhost:8080"), token)


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def write_images(
    pairs: list[tuple[str, str]],
    crops: dict[str, dict[str, Any]],
    preprocess: Path,
    pages: Path,
    images: Path,
) -> None:
    """Each cell's crop, copied as the CNN scored it, to images/crops/<page>/, and its context
    image, drawn from the scan, to images/context/<page>/."""
    rows = {(c["page"], c["row"]): c["box"] for c in crops.values()}
    by_page: dict[str, list[str]] = {}
    for c, _ in pairs:
        by_page.setdefault(crops[c]["page"], []).append(c)
    for page, cells in sorted(by_page.items()):
        for sub in ("crops", "context"):
            (images / sub / page).mkdir(parents=True, exist_ok=True)
        with Image.open(pages / f"{page}.jpg") as img:
            full = img.width
            # Half size decodes in a fraction of the time and is still twice the CNN's scale.
            img.draft("RGB", (img.width // 2, img.height // 2))
            scan = img.convert("RGB")
        scale = scan.width / full
        for c in sorted(cells):
            cell = crops[c]
            shutil.copyfile(
                preprocess / "crops" / page / f"{c}.png", images / "crops" / page / f"{c}.png"
            )
            around = context_box(
                cell["box"], rows.get((page, cell["row"] - 1)), rows.get((page, cell["row"] + 1))
            )
            context_image(scan, cell["box"], around, scale).save(
                images / "context" / page / f"{c}.jpg", quality=90
            )


def cmd_z0_tasks(a: argparse.Namespace) -> None:
    if (a.out / "key.json").exists() and not a.force:
        raise SystemExit(
            f"{a.out} already holds a key.json; pass --force to rebuild it, then remake any "
            "project imported from the old tasks"
        )
    scores = read_jsonl(a.baseline / "scores.jsonl")
    crops = {c["id"]: c for c in read_jsonl(a.preprocess / "crops.jsonl")}
    n_unflagged = sum(s["verdict"] != "struck" for s in scores)
    n_random = n_unflagged if a.all else a.n_random
    seed = secrets.randbits(64) if a.seed is None else a.seed
    pairs = z0_sample(scores, n_random, seed)
    missing = [
        c for c, _ in pairs if not (a.preprocess / "crops" / crops[c]["page"] / f"{c}.png").exists()
    ]
    if missing:
        raise SystemExit(f"{len(missing)} crops are missing from {a.preprocess}, e.g. {missing[0]}")
    pages = {crops[c]["page"] for c, _ in pairs}
    scans = sorted(pages - {p.stem for p in a.pages.glob("*.jpg")})
    if scans:
        raise SystemExit(f"{len(scans)} scans are missing from {a.pages}, e.g. {scans[0]}.jpg")
    cut = (read_manifest(a.preprocess) or {}).get("inputs", {})
    changed = sorted(
        p
        for p in pages
        if (h := cut.get(f"uos/pages/{p}.jpg")) and h != sha256_file(a.pages / f"{p}.jpg")
    )
    if changed:
        raise SystemExit(
            f"{len(changed)} scans in {a.pages} aren't the ones preprocess cut, e.g. {changed[0]}.jpg"
        )
    images = a.out / "images"
    if a.gcs_bucket:
        root = f"gs://{a.gcs_bucket}/{a.gcs_prefix.strip('/')}"
    else:
        try:
            root = LOCAL_FILES + images.resolve().relative_to(a.data_root.resolve()).as_posix()
        except ValueError:
            raise SystemExit(
                f"for local files --out must be under --data-root ({a.data_root}); "
                "or pass --gcs-bucket"
            ) from None
    if images.exists():
        shutil.rmtree(images)
    write_images(pairs, crops, a.preprocess, a.pages, images)
    tasks = z0_tasks(pairs, crops, root)
    manifest = read_manifest(a.baseline) or {}
    key = {
        "seed": seed,
        "n_random": n_random,
        "n_unflagged": n_unflagged,
        "baseline": {
            "git_commit": manifest.get("git_commit"),
            "data_version": manifest.get("data_version"),
            "scores_sha256": sha256_file(a.baseline / "scores.jsonl"),
        },
        "cells": dict(sorted(pairs)),
    }
    write_json(a.out / "tasks.json", tasks)
    write_json(a.out / "key.json", key)
    flags = sum(k == "flag" for _, k in pairs)
    print(f"{len(tasks)} tasks ({flags} flags, {n_random} unflagged) and their images -> {a.out}")


def cmd_setup(a: argparse.Namespace) -> None:
    ls = studio()
    if (found := ls.project(a.title)) is not None:
        raise SystemExit(f"project {a.title!r} already exists (id {found['id']}); nothing imported")
    tasks = json.loads(a.tasks.read_text(encoding="utf-8"))
    creds = Path(a.gcs_credentials).read_text(encoding="utf-8") if a.gcs_bucket else None
    pid = ls.create_project(a.title, a.config.read_text(encoding="utf-8"))
    try:
        if creds is not None:
            ls.add_gcs_storage(pid, a.gcs_bucket, a.storage, f"{a.storage} (GCS)", creds)
        else:
            ls.add_local_storage(pid, f"{DOCUMENT_ROOT}/{a.storage}", f"{a.storage} (local)")
        n = ls.import_tasks(pid, tasks)
    except Exception:
        # A half-made project would make every retry refuse as "already exists".
        ls.delete_project(pid)
        raise
    print(f"project {a.title!r}: {n} tasks -> {ls.url}/projects/{pid}/data")


def cmd_export(a: argparse.Namespace) -> None:
    ls = studio()
    if (found := ls.project(a.title)) is None:
        raise SystemExit(f"no project {a.title!r} at {ls.url}")
    export = ls.export(found["id"])
    write_json(a.out, export)
    print(f"{len(export)} tasks -> {a.out}")


def cmd_z0_summary(a: argparse.Namespace) -> None:
    key = json.loads((a.labels / "key.json").read_text(encoding="utf-8"))
    rows = parse_export(json.loads((a.labels / "export.json").read_text(encoding="utf-8")))
    write_jsonl(a.labels / "labels.jsonl", sorted(rows, key=lambda r: r["id"]))
    s = summarize(rows, key)
    write_json(a.labels / "summary.json", s)
    for k in ("flag", "random"):
        c = s[k]
        unsure = c["Can't tell"]
        print(
            f"{k:6s} {c['labelled']:3d} of {c['of']:3d} labelled: {c['Struck']} struck, "
            f"{c['Not struck']} not, {unsure} can't tell"
        )
    if s["precision"] is not None:
        lo, hi = s["precision_95"]
        print(f"precision on flags: {s['precision']:.1%} (95% {lo:.1%}-{hi:.1%})")
    if s["unflagged_struck_share"] is not None:
        lo, hi = s["unflagged_struck_share_95"]
        print(
            f"struck among unflagged: {s['unflagged_struck_share']:.1%} (95% {lo:.1%}-{hi:.1%}), "
            f"about {s['unflagged_struck_estimate']:.0f} of {key['n_unflagged']} cells"
        )


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m src.labeling", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser(
        "z0-tasks", help="Z0's flags plus a random sample, or every cell, as tasks with images"
    )
    t.add_argument("--baseline", type=Path, required=True)
    t.add_argument("--preprocess", type=Path, required=True)
    t.add_argument("--pages", type=Path, required=True, help="the scans (ingest's uos/pages)")
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--n-random", type=int, default=N_RANDOM)
    t.add_argument("--all", action="store_true", help="every unflagged cell, not --n-random")
    t.add_argument("--seed", type=int, help="default: drawn fresh, kept only in key.json")
    t.add_argument("--force", action="store_true", help="rebuild an --out that holds a key.json")
    t.add_argument(
        "--data-root",
        type=Path,
        default=Path(os.environ.get("DATA_DIR") or "data"),
        help="the folder Label Studio serves local files from (default: $DATA_DIR, else data)",
    )
    t.add_argument("--gcs-bucket", help="GCS bucket for image URLs (default: local-files)")
    t.add_argument(
        "--gcs-prefix",
        default="z0-audit",
        help="the images' folder in the bucket (default: z0-audit)",
    )
    s = sub.add_parser("setup", help="create a project, its storage and its tasks")
    s.add_argument("--title", required=True)
    s.add_argument("--config", type=Path, required=True)
    s.add_argument("--tasks", type=Path, required=True)
    s.add_argument("--storage", required=True, help="folder under the data root or GCS prefix")
    s.add_argument("--gcs-bucket", help="GCS bucket for source storage (default: local-files)")
    s.add_argument(
        "--gcs-credentials",
        default="../secrets/label-studio-sa.json",
        help="path to the SA key JSON (default: ../secrets/label-studio-sa.json)",
    )
    e = sub.add_parser("export", help="a project's tasks and annotations as JSON")
    e.add_argument("--title", required=True)
    e.add_argument("--out", type=Path, required=True)
    z = sub.add_parser("z0-summary", help="labels.jsonl and Z0's precision from an export")
    z.add_argument("--labels", type=Path, required=True, help="folder with key.json, export.json")
    a = p.parse_args(argv)
    try:
        {
            "z0-tasks": cmd_z0_tasks,
            "setup": cmd_setup,
            "export": cmd_export,
            "z0-summary": cmd_z0_summary,
        }[a.cmd](a)
    except StudioError as err:
        print(f"label studio: {err}", file=sys.stderr)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
