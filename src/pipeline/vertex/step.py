"""One training stage as a Vertex AI Pipelines step.

A stage builds its `--out` in a temporary folder and renames it into place, which Vertex's
`/gcs/` FUSE mount may refuse, so each step runs the stage unchanged on local disk and moves its
folder to and from GCS as one tar: `<run>/<stage>.tar`. `train` first fetches the three input
tars, manifests included, since it checks every crop against the hash its stage recorded. Its
nine output files also go up unpacked, under `<run>/train/`, for browsing. `gate` runs on train's
tar; its verdict goes up as `<run>/gate.json`, and a model it passes is published under
`models/strikenet/<run name>/` in the same bucket: the ONNX, its meta, then the verdict, which marks
the folder complete. Each is created, never replaced, so a run name that has published a model
before is refused rather than mixed with it. The stage's exit code is
this script's (0 done, 2 a refusal, anything else a bug).

    /usr/local/bin/python3 /app/vertex_step.py hwg --run gs://bucket/training/2026-11-09-abc1234
    /usr/local/bin/python3 /app/vertex_step.py train --run gs://... [--] [--steps 0]
    /usr/local/bin/python3 /app/vertex_step.py gate --run gs://...

Runs with the stage image's system python, named in full since the stage venv's `python3` is
first on PATH; only google-cloud-storage is added to it. The stage itself runs in its venv, the
image's `python`.
"""

import argparse
import shlex
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

DATA = Path("/tmp/data")
INPUTS = {
    "hwg": [],
    "printed": [],
    "printtrain": [],
    "train": ["hwg", "printed", "printtrain"],
    "gate": ["train"],
}
MODELS = "models/strikenet"


def stage_command(stage: str, data: Path, extra: list[str]) -> list[str]:
    """The stage's own command, as its Dockerfile gives it, with `--out` under `data`."""
    if stage == "train":
        return [
            "python",
            "-m",
            "pipeline.train",
            "--in",
            str(data / "hwg"),
            "--printed",
            str(data / "printed"),
            "--print-train",
            str(data / "printtrain"),
            "--out",
            str(data / "train"),
            *extra,
        ]
    if stage == "gate":
        return [
            "python",
            "-m",
            "pipeline.train.gate",
            "--in",
            str(data / "train"),
            "--out",
            str(data / "gate"),
            *extra,
        ]
    return ["python", "-m", f"pipeline.{stage}", "--out", str(data / stage), *extra]


def split_gs(url: str) -> tuple[str, str]:
    if not url.startswith("gs://") or "/" not in url[5:]:
        raise SystemExit(f"--run must be gs://bucket/prefix, not {url!r}")
    bucket, _, prefix = url[5:].partition("/")
    return bucket, prefix.rstrip("/")


def _portable(member: tarfile.TarInfo) -> tarfile.TarInfo | None:
    """Leaves out a link to an absolute path, which the next step's unpack refuses and which
    points at nothing there: W&B's run folder holds one, to a log in the container's cache."""
    if (member.issym() or member.islnk()) and member.linkname.startswith("/"):
        return None
    return member


def pack(folder: Path, tar_path: Path) -> None:
    with tarfile.open(tar_path, "w") as tar:
        tar.add(folder, arcname=folder.name, filter=_portable)


def unpack(tar_path: Path, into: Path) -> None:
    with tarfile.open(tar_path) as tar:
        tar.extractall(into, filter="data")


def fetch_inputs(bucket: Any, prefix: str, stages: list[str], data: Path, tmp: Path) -> None:
    for name in stages:
        tar_path = tmp / f"{name}.tar"
        print(f"fetching gs://{bucket.name}/{prefix}/{name}.tar", flush=True)
        bucket.blob(f"{prefix}/{name}.tar").download_to_filename(tar_path)
        unpack(tar_path, data)
        tar_path.unlink()


def store_output(bucket: Any, prefix: str, stage: str, folder: Path, tmp: Path) -> None:
    tar_path = tmp / f"{stage}.tar"
    pack(folder, tar_path)
    print(f"storing gs://{bucket.name}/{prefix}/{stage}.tar", flush=True)
    bucket.blob(f"{prefix}/{stage}.tar").upload_from_filename(tar_path)
    if stage == "train":
        for file in sorted(p for p in folder.rglob("*") if p.is_file()):
            rel = file.relative_to(folder)
            if rel.parts[0] == "wandb":
                continue
            bucket.blob(f"{prefix}/train/{rel.as_posix()}").upload_from_filename(file)
    if stage == "gate":
        bucket.blob(f"{prefix}/gate.json").upload_from_filename(folder / "gate.json")
        if (folder / "model").is_dir():
            publish(bucket, prefix, folder)


def publish(bucket: Any, prefix: str, folder: Path) -> None:
    from google.api_core.exceptions import PreconditionFailed

    target = f"{MODELS}/{prefix.rsplit('/', 1)[-1]}"
    for file in [*sorted((folder / "model").iterdir()), folder / "gate.json"]:
        key = f"{target}/{file.name}"
        print(f"publishing gs://{bucket.name}/{key}", flush=True)
        try:
            bucket.blob(key).upload_from_filename(file, if_generation_match=0)
        except PreconditionFailed:
            print(
                f"gs://{bucket.name}/{key} exists: this run name has published a model before; "
                "submit again with a new --run",
                file=sys.stderr,
                flush=True,
            )
            raise SystemExit(2) from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("stage", choices=sorted(INPUTS))
    parser.add_argument("--run", required=True, help="gs://bucket/prefix the run's tars live under")
    parser.add_argument("extra", nargs="*", help="passed to the stage after its own arguments")
    args = parser.parse_args(argv)
    extra = [a for word in args.extra for a in shlex.split(word)]

    from google.cloud import storage

    bucket_name, prefix = split_gs(args.run)
    bucket = storage.Client().bucket(bucket_name)
    DATA.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DATA.parent) as tmp_dir:
        tmp = Path(tmp_dir)
        fetch_inputs(bucket, prefix, INPUTS[args.stage], DATA, tmp)
        command = stage_command(args.stage, DATA, extra)
        print("running", shlex.join(command), flush=True)
        code = subprocess.run(command).returncode
        if code != 0:
            print(f"{args.stage} exited {code}", file=sys.stderr, flush=True)
            return code
        store_output(bucket, prefix, args.stage, DATA / args.stage, tmp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
