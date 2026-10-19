import argparse
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

MANIFEST = "manifest.json"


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


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def read_manifest(stage_dir: Path) -> dict[str, Any] | None:
    path = stage_dir / MANIFEST
    return json.loads(path.read_text()) if path.exists() else None


def git_commit() -> str | None:
    """The code's commit: GIT_COMMIT when a container sets it, else the checkout's HEAD, marked
    -dirty when the checkout has uncommitted changes, since then HEAD is not the code that ran."""
    if commit := os.environ.get("GIT_COMMIT"):
        return commit
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=10
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True, text=True, check=True, timeout=10
        ).stdout
    except OSError, subprocess.SubprocessError:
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
    manifest = {
        "stage": stage,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "data_version": upstream.get("data_version") or os.environ.get("DATA_VERSION"),
        "upstream": {k: upstream.get(k) for k in ("stage", "created", "params", "upstream")},
        "inputs": {p.relative_to(in_dir).as_posix(): sha256_file(p) for p in sorted(inputs)},
        "params": params,
        **extra,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
