import pytest

from src.pipeline import tracking


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("WANDB_ENTITY", "WANDB_PROJECT", "WANDB_API_KEY", "WANDB_MODE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GIT_COMMIT", "abc123")


def test_defaults_to_team_project_offline_without_key():
    s = tracking.run_settings("train", {"lr": 0.01})
    assert s["entity"] == "wilpappi-harvard-university"
    assert s["project"] == "climate-data-rescue"
    assert s["job_type"] == "train"
    assert s["config"] == {"lr": 0.01, "git_commit": "abc123"}
    assert s["mode"] == "offline"


def test_env_overrides_and_key_logs_online(monkeypatch):
    monkeypatch.setenv("WANDB_ENTITY", "someone")
    monkeypatch.setenv("WANDB_PROJECT", "elsewhere")
    monkeypatch.setenv("WANDB_API_KEY", "x")
    s = tracking.run_settings("train")
    assert (s["entity"], s["project"]) == ("someone", "elsewhere")
    assert "mode" not in s


def test_explicit_mode_is_left_to_wandb(monkeypatch):
    monkeypatch.setenv("WANDB_MODE", "disabled")
    assert "mode" not in tracking.run_settings("train")


def test_init_run_logs_nothing_when_disabled(monkeypatch, tmp_path):
    pytest.importorskip("wandb")
    monkeypatch.setenv("WANDB_MODE", "disabled")
    monkeypatch.setenv("WANDB_DIR", str(tmp_path))
    run = tracking.init_run("test", {"a": 1})
    run.log({"loss": 0.5})
    run.finish()
