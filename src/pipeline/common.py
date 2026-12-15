import argparse
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable, Iterator

if TYPE_CHECKING:
    import numpy as np

MANIFEST = "manifest.json"
# Page names become file names, so they may not climb out of a stage's folder.
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")

log = logging.getLogger("pipeline")


# Raised so rarely that Niles, Wilson and Vivian each claim to have seen it only once.
class StageError(Exception):
    """A stage refuses to run; the message says why."""


def stage_args(description: str, argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--in", dest="in_dir", type=Path, required=True, help="previous stage's output"
    )
    parser.add_argument(
        "--out", dest="out_dir", type=Path, required=True, help="this stage's output"
    )
    return parser.parse_args(argv)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pixels_sha256(pixels: "np.ndarray") -> str:
    """A crop as the model sees it. Its PNG's bytes vary with the zlib build, its pixels don't; each
    crops.jsonl row carries this, so a hash of crops.jsonl pins every crop."""
    h = hashlib.sha256(f"{pixels.shape[0]}x{pixels.shape[1]}:".encode())
    h.update(pixels.astype("uint8", copy=False).tobytes())
    return h.hexdigest()


def pixels_digest(hashes: Iterable[str]) -> str:
    """One sha256 for a set of crops' pixel hashes, whatever their order."""
    return hashlib.sha256("\n".join(sorted(set(hashes))).encode()).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise StageError(f"{path}:{n}: not JSON ({e.msg})") from None
    return rows


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def read_manifest(stage_dir: Path) -> dict[str, Any] | None:
    path = stage_dir / MANIFEST
    if not path.exists():
        return None
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StageError(f"{path} can't be read ({e}); rerun the stage that wrote it") from None
    if not isinstance(manifest, dict):
        raise StageError(f"{path} is not a stage's manifest; rerun the stage that wrote it")
    return manifest


def require_upstream(in_dir: Path, stage: str) -> dict[str, Any]:
    """The previous stage's manifest, refusing a folder some other stage wrote."""
    manifest = read_manifest(in_dir)
    if manifest is None or manifest.get("stage") != stage:
        found = "no manifest.json" if manifest is None else f"a {manifest.get('stage')} manifest"
        raise StageError(f"{in_dir} is not a {stage} output ({found}); run the {stage} stage first")
    return manifest


@contextmanager
def stage_output(out_dir: Path, stage: str) -> Iterator[Path]:
    """A fresh folder to write into, which replaces out_dir only once the stage succeeds, so a
    rerun leaves no stale file beside new ones and a failed run leaves the last good output.
    out_dir must be empty or this stage's own earlier output: a mistyped --out is refused rather
    than emptied."""
    # "." has no name to put a work folder beside, and a link would be replaced, not its target
    out_dir = out_dir.resolve()
    if out_dir.exists():
        try:
            previous = read_manifest(out_dir) if out_dir.is_dir() else None
        except StageError:  # unreadable, so not known to be this stage's: refused below
            previous = None
        if not out_dir.is_dir() or (
            any(out_dir.iterdir()) and (previous or {}).get("stage") != stage
        ):
            raise StageError(
                f"{out_dir} holds something other than a {stage} output; not replacing it"
            )
        # A mount point can't be renamed or removed: rmtree would empty it and then fail,
        # losing the last good output.
        if os.path.ismount(out_dir):
            raise StageError(
                f"{out_dir} is a mount point; mount the folder above it so the stage can replace it"
            )
    work = out_dir.with_name(f".{out_dir.name}.{stage}-{os.getpid()}")
    old = work.with_name(f"{work.name}-old")
    try:
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        # A run killed mid-swap leaves these, under the same names in a container (always PID 1)
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)
        work.mkdir()
    except OSError as e:
        raise StageError(f"can't write {out_dir} ({e}); choose an --out you can write") from None
    try:
        yield work
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    if out_dir.exists():
        out_dir.rename(old)
        work.rename(out_dir)
        shutil.rmtree(old)
    else:
        work.rename(out_dir)


def git_commit() -> str | None:
    """The pipeline code's commit: GIT_COMMIT when a container sets it, else the HEAD of the
    checkout this file lives in (not the caller's working directory), marked -dirty when that
    checkout has uncommitted changes, since then HEAD is not the code that ran."""
    if commit := os.environ.get("GIT_COMMIT"):
        return commit
    here = Path(__file__).resolve().parent
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=here,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=here,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError):  # fmt: skip
        return None
    return f"{head}-dirty" if status.strip() else head or None


def write_manifest(
    in_dir: Path,
    out_dir: Path,
    stage: str,
    inputs: Iterable[Path],
    params: dict[str, Any],
    **extra: Any,
) -> dict[str, Any]:
    """Record what this stage read, by sha256, and carry the data version down the chain."""
    upstream = read_manifest(in_dir) or {}
    data_version = upstream.get("data_version") or os.environ.get("DATA_VERSION")
    if data_version is None:
        log.warning("no data version upstream or in DATA_VERSION; the manifest records none")
    manifest = {
        "stage": stage,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "data_version": data_version,
        "upstream": {k: upstream.get(k) for k in ("stage", "created", "params", "upstream")},
        "inputs": {p.relative_to(in_dir).as_posix(): sha256_file(p) for p in sorted(inputs)},
        "params": params,
        **extra,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
