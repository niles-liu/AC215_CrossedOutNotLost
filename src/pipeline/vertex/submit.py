"""Compile the training pipeline and submit it to Vertex AI Pipelines.

    uv run --project src/pipeline/vertex python -m src.pipeline.vertex.submit [--train-args "--steps 0"] [--wait]

The images are the ones `cloudbuild.yaml` built for `--tag` (HEAD by default). The run's tars go
under gs://ac215-group8-pipeline-data/training/<run>/, the pipeline's own artifacts under
.../vertex/. The W&B key comes from Secret Manager (`wandb-api-key`), read here, since Vertex
can't hand a secret to a container as an environment variable.
"""

import argparse
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from .pipeline import PROJECT, REGION, make_pipeline

BUCKET = "ac215-group8-pipeline-data"
PIPELINE_ROOT = f"gs://{BUCKET}/vertex"
SERVICE_ACCOUNT = f"vertex-pipelines@{PROJECT}.iam.gserviceaccount.com"
WANDB_SECRET = "wandb-api-key"


def head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()


def wandb_key() -> str:
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT}/secrets/{WANDB_SECRET}/versions/latest"
    return client.access_secret_version(request={"name": name}).payload.data.decode().strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--tag", default=None, help="image tag (default: HEAD)")
    parser.add_argument("--run", default=None, help="run name (default: <date>-<short sha>)")
    parser.add_argument(
        "--train-args", default="", help='extra arguments for train, e.g. "--steps 0"'
    )
    parser.add_argument("--wait", action="store_true", help="block until the run ends")
    args = parser.parse_args(argv)

    from google.cloud import aiplatform
    from kfp import compiler

    tag = args.tag or head()
    run = args.run or f"{datetime.now(UTC):%Y-%m-%d}-{tag[:7]}"
    run_prefix = f"gs://{BUCKET}/training/{run}"

    with tempfile.TemporaryDirectory() as tmp:
        template = Path(tmp) / "training.yaml"
        compiler.Compiler().compile(make_pipeline(tag), str(template))
        aiplatform.init(project=PROJECT, location=REGION, staging_bucket=PIPELINE_ROOT)
        job = aiplatform.PipelineJob(
            display_name=f"climate-data-rescue-training-{run}",
            template_path=str(template),
            pipeline_root=PIPELINE_ROOT,
            parameter_values={
                "run": run_prefix,
                "git_commit": tag,
                "wandb_api_key": wandb_key(),
                "train_args": args.train_args,
                "service_account": SERVICE_ACCOUNT,
            },
            enable_caching=False,
        )
        job.submit(service_account=SERVICE_ACCOUNT)
    print(f"run:      {run_prefix}")
    print(f"console:  {job._dashboard_uri()}")
    if args.wait:
        job.wait()
        print(f"state:    {job.state.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
