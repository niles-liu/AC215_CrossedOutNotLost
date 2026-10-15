"""What the stages send (PREREG.md, Arms and inputs, Cells, Operations)."""

from bench import plans


def test_gpt6_goes_at_flex_but_the_smoke_test_and_latency_sample_use_the_standard_tier():
    flex = {"batch": False, "service_tier": "flex"}
    batched, plain = {"batch": True}, {"batch": False}
    modes = [plans.mode("test", m) for m in (flex, batched, plain)]
    assert modes == ["flex", "batch", "sequential"]
    assert [plans.mode("smoke-batch", m) for m in (flex, batched)] == ["flex", "batch"]
    assert {plans.mode(stage, flex) for stage in ("smoke", "latency")} == {"sequential"}


def test_the_test_stage_sends_c1p_at_r0_tiles_where_chosen_and_paraphrases_to_flagships(
    monkeypatch,
):
    models = {
        "flag-a": {"role": "flagship", "provider": "a"},
        "small-a": {"role": "ladder", "provider": "a"},
        "flag-b": {"role": "flagship", "provider": "b"},
        "ceiling": {"role": "ceiling", "provider": "a"},  # runs only its own subset
    }
    choices = {"a": {"rbest": "R4", "image": "C2-tiled"}, "b": {"rbest": "R2", "image": "C2"}}
    monkeypatch.setattr(plans, "config", {"models": models, "choices": choices}.__getitem__)
    monkeypatch.setattr(plans, "test_pages", lambda: [{"page_id": "G0.test-000.p0"}])
    monkeypatch.setattr(plans, "_splits", lambda: {"G0.test-000.p0": "test"})
    monkeypatch.setattr(plans, "guard_test_pages", lambda pages: None)  # tested in test_arms
    arms = {i.cell.arm for i in plans.items("test")}
    for k, r in (("flag-a", "R4"), ("small-a", "R4"), ("flag-b", "R2")):
        assert {f"{k}:{x}:{inp}" for x in ("R0", "R1", r) for inp in ("C1", "C2")} <= arms
        assert f"{k}:R0:C1p" in arms and f"{k}:R1:C1p" not in arms
    assert {a for a in arms if "C2-tiled" in a} == {"flag-a:R4:C2-tiled", "small-a:R4:C2-tiled"}
    assert {a.split(":")[0] for a in arms if ":p" in a} == {"flag-a", "flag-b"}
    assert not any(a.startswith("ceiling") for a in arms)
