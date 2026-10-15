"""What the stages send (PREREG.md, Arms and inputs, Cells, Operations)."""

import pytest

from bench import plans

TEST, DEV = "G0.test-000.p0", "G0.dev-000.p0"


@pytest.fixture
def arms(monkeypatch):
    """The arms a stage sends, for two providers' flagships, a ladder model, Grok and the ceiling
    model, over one test page and one dev page."""
    models = {
        "flag-a": {"role": "flagship", "provider": "a"},
        "small-a": {"role": "ladder", "provider": "a"},
        "flag-b": {"role": "flagship", "provider": "b"},
        "grok": {"role": "flagship", "provider": "xai"},
        "ceiling": {"role": "ceiling", "provider": "a"},  # runs only its own subset
    }
    choices = {
        "a": {"rbest": "R4", "image": "C2-tiled"},
        "b": {"rbest": "R2", "image": "C2"},
        "xai": {"rbest": "R3", "image": "C2"},
    }
    monkeypatch.setattr(plans, "config", {"models": models, "choices": choices}.__getitem__)
    monkeypatch.setattr(plans, "test_pages", lambda: [{"page_id": TEST}])
    monkeypatch.setattr(plans, "dev_pages", lambda: {"ladder": [DEV]})
    monkeypatch.setattr(plans, "_splits", lambda: {TEST: "test", DEV: "dev"})
    monkeypatch.setattr(plans, "guard_test_pages", lambda pages: None)  # tested in test_arms
    monkeypatch.setattr(plans, "LATENCY_PAGES", 1)
    return lambda stage: {i.cell.arm for i in plans.items(stage)}


def test_gpt6_goes_at_flex_but_the_smoke_test_and_latency_sample_use_the_standard_tier():
    flex = {"batch": False, "service_tier": "flex"}
    batched, plain = {"batch": True}, {"batch": False}
    modes = [plans.mode("test", m) for m in (flex, batched, plain)]
    assert modes == ["flex", "batch", "sequential"]
    assert [plans.mode("smoke-batch", m) for m in (flex, batched)] == ["flex", "batch"]
    assert {plans.mode(stage, flex) for stage in ("smoke", "latency")} == {"sequential"}


def test_the_test_stage_sends_c1p_at_r0_tiles_where_chosen_and_paraphrases_to_flagships(arms):
    sent = arms("test")
    for k, r in (("flag-a", "R4"), ("small-a", "R4"), ("flag-b", "R2")):
        assert {f"{k}:{x}:{inp}" for x in ("R0", "R1", r) for inp in ("C1", "C2")} <= sent
        assert f"{k}:R0:C1p" in sent and f"{k}:R1:C1p" not in sent
    assert {a for a in sent if "C2-tiled" in a} == {"flag-a:R4:C2-tiled", "small-a:R4:C2-tiled"}
    assert {a.split(":")[0] for a in sent if ":p" in a} == {"flag-a", "flag-b", "grok"}
    assert not any(a.startswith("ceiling") for a in sent)


def test_xais_pdf_route_runs_at_r0_only(arms):
    grok = {a for a in arms("test") if a.startswith("grok:") and ":p" not in a}
    assert grok == {"grok:R0:C1", "grok:R0:C2", "grok:R1:C2", "grok:R3:C2", "grok:R0:C1p"}


def test_the_ladder_picks_r_best_on_c2_then_tries_it_tiled_and_latency_times_r_best(arms):
    assert arms("ladder") == {f"small-a:R{i}:C2" for i in range(7)}
    assert arms("ladder-tiled") == {"small-a:R4:C2-tiled"}
    assert arms("latency") == {"flag-a:R4:C2", "small-a:R4:C2", "flag-b:R2:C2", "grok:R3:C2"}
