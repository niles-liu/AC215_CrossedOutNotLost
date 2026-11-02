"""Download and extract UoS naval logbook pages from Zenodo.

Writes <out>/uos/pages/<stem>.jpg, <out>/uos/cells.jsonl and <out>/manifest.json.
"""

import argparse
import hashlib
import json
import logging
import re
import shutil
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.request import urlretrieve

from ..common import (
    MANIFEST,
    SAFE_NAME,
    StageError,
    git_commit,
    sha256_file,
    stage_output,
    write_jsonl,
)

log = logging.getLogger("pipeline.ingest")

ZENODO_DOI = "10.5281/zenodo.15730546"
ZENODO_URL = "https://zenodo.org/records/15730546/files/UoS_Data_Rescue.zip"
EXPECTED_MD5 = "4a80004d8cf9d943bee94371d61ca565"
NAVAL = re.compile(r"^(Bear|Tennessee)-", re.IGNORECASE)


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    log.info("downloading %s", url)
    urlretrieve(url, dest)
    log.info("saved to %s", dest)


def run(out: Path, zip_path: Path) -> dict[str, Any]:
    md5 = md5_file(zip_path)
    if md5 != EXPECTED_MD5:
        raise StageError(
            f"zip md5 is {md5}, expected {EXPECTED_MD5}; the file may be corrupt or the wrong version"
        )

    outer = zipfile.ZipFile(zip_path)
    tde_name = next((n for n in outer.namelist() if n.endswith("TDE_dataset.json")), None)
    if tde_name is None:
        raise StageError("UoS_Data_Rescue_TDE_dataset.json not found in the zip")
    tde = json.loads(outer.read(tde_name))

    images_name = next((n for n in outer.namelist() if n.endswith("Images.zip")), None)
    if images_name is None:
        raise StageError("Images.zip not found in the zip")
    images_zip = zipfile.ZipFile(BytesIO(outer.read(images_name)))
    by_name = {Path(n).name: n for n in images_zip.namelist() if not n.endswith("/")}

    pages_dir = out / "uos" / "pages"
    pages_dir.mkdir(parents=True)
    rows: list[dict[str, Any]] = []
    pages: list[Path] = []

    for page in tde:
        name = Path(page["img_path"]).name
        if not NAVAL.match(name):
            continue
        stem = Path(name).stem
        if not SAFE_NAME.fullmatch(stem):
            log.warning("skipping page with unsafe name: %s", stem)
            continue
        if name not in by_name:
            log.warning("no image for %s", name)
            continue

        target = pages_dir / f"{stem}.jpg"
        with images_zip.open(by_name[name]) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
        pages.append(target)

        for cell in page["cell_info"]:
            rows.append({"page": stem, "box": cell["cell"][:4], "text": cell.get("text") or ""})

    if not pages:
        raise StageError("no Bear-* or Tennessee-* pages found in the dataset")

    cells_path = out / "uos" / "cells.jsonl"
    write_jsonl(cells_path, rows)

    all_files = sorted([cells_path, *pages])
    manifest: dict[str, Any] = {
        "stage": "ingest",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "data_version": f"zenodo:{ZENODO_DOI} md5:{EXPECTED_MD5}",
        "source": "UoS_Data_Rescue v1.0, CC-BY 4.0; US naval pages (USS Bear, USS Tennessee)",
        "params": {"pages": "Bear-* and Tennessee-* in the TDE dataset"},
        "outputs": {p.relative_to(out).as_posix(): sha256_file(p) for p in all_files},
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    log.info("%d pages, %d cells -> %s", len(pages), len(rows), out / "uos")
    return {"n_pages": len(pages), "n_cells": len(rows)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--out", dest="out_dir", type=Path, required=True, help="output directory")
    parser.add_argument("--zip", dest="zip_path", type=Path, default=None, help="local zip path")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")

    try:
        with stage_output(args.out_dir, "ingest") as out:
            if args.zip_path is not None:
                run(out, args.zip_path)
            else:
                with tempfile.TemporaryDirectory() as td:
                    zip_path = Path(td) / "UoS_Data_Rescue.zip"
                    download(ZENODO_URL, zip_path)
                    run(out, zip_path)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
