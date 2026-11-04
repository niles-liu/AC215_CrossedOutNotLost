"""Weights & Biases runs for the team's project.

Entity and project default to the team's (wilpappi-harvard-university/climate-data-rescue, a
team in the wilpappi-harvard-university-org organization, which W&B does not log to directly);
WANDB_ENTITY and WANDB_PROJECT override them. With no WANDB_API_KEY (and no WANDB_MODE) a run logs
offline, so a stage works without the key; `wandb sync` uploads it later.

`python -m src.pipeline.tracking` logs a small smoke run and prints its URL: the setup check.
"""

import os
from typing import Any

from .common import git_commit

ENTITY = "wilpappi-harvard-university"
PROJECT = "climate-data-rescue"


def run_settings(stage: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """The keyword arguments `init_run` passes to `wandb.init`."""
    settings: dict[str, Any] = {
        "entity": os.environ.get("WANDB_ENTITY") or ENTITY,
        "project": os.environ.get("WANDB_PROJECT") or PROJECT,
        "job_type": stage,
        "config": {**(config or {}), "git_commit": git_commit()},
    }
    if not os.environ.get("WANDB_MODE") and not os.environ.get("WANDB_API_KEY"):
        settings["mode"] = "offline"
    return settings


def init_run(stage: str, config: dict[str, Any] | None = None, **kwargs: Any) -> Any:
    """A W&B run for one stage; extra keyword arguments go to `wandb.init` as they are."""
    import wandb

    return wandb.init(**{**run_settings(stage, config), **kwargs})


def main() -> int:
    run = init_run("smoke", {"note": "W&B setup check"}, tags=["smoke"])
    for step in range(5):
        run.log({"loss": 1 / (step + 1)}, step=step)
    print(run.url or f"offline run in {run.dir}")
    run.finish()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
