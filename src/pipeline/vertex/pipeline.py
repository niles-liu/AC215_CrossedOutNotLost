"""The training stages as one Vertex AI pipeline: hwg, printed and printtrain in parallel, then
train as a Vertex custom job once all three are in, then the gate, which publishes the new model
only if it beats the shipped one (`src/pipeline/train/gate.py`).

Each step is a stage image with `vertex_step.py` layered on (`Dockerfile` here), which runs the
stage unchanged on local disk and moves its folder to and from `<run>/<stage>.tar` in GCS. The
images are compile-time constants, so `make_pipeline` takes their tag; `run`, `train_args`,
`git_commit` and `wandb_api_key` are run-time parameters (`submit.py` sets them).
"""

from typing import Any

from google_cloud_pipeline_components.v1.custom_job import CustomTrainingJobOp
from kfp import dsl

PROJECT = "ac215-group8"
REGION = "us-central1"
REPO = f"{REGION}-docker.pkg.dev/{PROJECT}/climate-data-rescue"
# The image's system python, which has google-cloud-storage; the stage venv is first on PATH and
# has a `python3` of its own, so a bare `python3` would run the wrapper without it.
PYTHON = "/usr/local/bin/python3"
STEP = "/app/vertex_step.py"
# The stages run on CPU; e2-standard-4 has the 16 GB that holds hwg's zip and train's 1.9 GB peak
# with room, and torch's threads use the four cores.
MACHINE = "e2-standard-4"
# hwg writes 64,550 files; the others are smaller. Pipeline steps get these as limits.
STEP_CPU = "4"
STEP_MEMORY = "16G"


def image(stage: str, tag: str) -> str:
    """printtrain runs from printed's image, as the stage Dockerfiles say."""
    return f"{REPO}/pipeline-{'printed' if stage == 'printtrain' else stage}:{tag}"


def make_pipeline(tag: str) -> Any:
    hwg_image, printed_image, train_image = (image(s, tag) for s in ("hwg", "printed", "train"))

    @dsl.container_component
    def hwg(run: str, git_commit: str) -> dsl.ContainerSpec:
        return dsl.ContainerSpec(
            image=hwg_image,
            command=["env", f"GIT_COMMIT={git_commit}", PYTHON, STEP],
            args=["hwg", "--run", run],
        )

    @dsl.container_component
    def printed(run: str, git_commit: str) -> dsl.ContainerSpec:
        return dsl.ContainerSpec(
            image=printed_image,
            command=["env", f"GIT_COMMIT={git_commit}", PYTHON, STEP],
            args=["printed", "--run", run],
        )

    @dsl.container_component
    def printtrain(run: str, git_commit: str) -> dsl.ContainerSpec:
        return dsl.ContainerSpec(
            image=printed_image,
            command=["env", f"GIT_COMMIT={git_commit}", PYTHON, STEP],
            args=["printtrain", "--run", run],
        )

    @dsl.container_component
    def gate(run: str, git_commit: str) -> dsl.ContainerSpec:
        return dsl.ContainerSpec(
            image=train_image,
            command=["env", f"GIT_COMMIT={git_commit}", PYTHON, STEP],
            args=["gate", "--run", run],
        )

    @dsl.pipeline(
        name="climate-data-rescue-training",
        description="hwg, printed and printtrain, then StrikeNet's fine-tune (train) as a custom "
        "job, then the gate that lets it through only if it beats the shipped model",
    )
    def training(
        run: str,
        git_commit: str,
        wandb_api_key: str,
        train_args: str = "",
        service_account: str = f"vertex-pipelines@{PROJECT}.iam.gserviceaccount.com",
    ) -> None:
        data_steps = []
        for component in (hwg, printed, printtrain):
            task = component(run=run, git_commit=git_commit)
            task.set_cpu_limit(STEP_CPU).set_memory_limit(STEP_MEMORY)
            task.set_caching_options(False)
            data_steps.append(task)

        train = CustomTrainingJobOp(
            project=PROJECT,
            location=REGION,
            display_name="climate-data-rescue-train",
            worker_pool_specs=[
                {
                    "machine_spec": {"machine_type": MACHINE},
                    "replica_count": 1,
                    "container_spec": {
                        "image_uri": train_image,
                        "command": [PYTHON, STEP],
                        # train_args is one word to the wrapper, which splits it like a shell.
                        "args": ["train", "--run", run, "--", train_args],
                        # Vertex can't inject a secret as an environment variable, so submit.py
                        # reads the key from Secret Manager and passes it as a parameter.
                        "env": [
                            {"name": "GIT_COMMIT", "value": git_commit},
                            {"name": "WANDB_API_KEY", "value": wandb_api_key},
                        ],
                    },
                }
            ],
            service_account=service_account,
            base_output_directory=run,
        )
        train.set_caching_options(False)
        for step in data_steps:
            train.after(step)
        check = gate(run=run, git_commit=git_commit)
        check.set_caching_options(False)
        check.after(train)

    return training
