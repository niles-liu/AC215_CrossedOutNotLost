"""What the stages send (PREREG.md, Arms and inputs, Cells, Operations)."""

import pytest

from bench import plans

TEST, DEV, SCAN = "G0.test-000.p0", "G0.dev-000.p0", "G5.0001-001.p0"


@pytest.fixture
def arms(monkeypatch):
    """The arms a stage sends, for two providers' flagships, a ladder model, Grok and the ceiling
    model, over one test page, one dev page and one G5 page."""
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
    budget = {"drop_order": ["test:R1 paraphrases", "fable", "qa"], "dropped": []}
    config = {"models": models, "choices": choices, "budget": budget}
    monkeypatch.setattr(plans, "config", config.__getitem__)
    monkeypatch.setattr(plans, "test_pages", lambda: [{"page_id": TEST, "set": "G0"}])
    monkeypatch.setattr(plans, "g5_pages", lambda: [{"page_id": SCAN, "set": "G5"}])
    monkeypatch.setattr(plans, "dev_pages", lambda: {"ladder": [DEV], "repeats": [DEV]})
    monkeypatch.setattr(plans, "_splits", lambda: {TEST: "test", DEV: "dev", SCAN: "test"})
    monkeypatch.setattr(plans, "guard_test_pages", lambda pages: None)  # tested in test_arms
    monkeypatch.setattr(plans, "LATENCY_PAGES", 2)
    return lambda stage, page=None: {
        i.cell.arm for i in plans.items(stage) if page in (None, i.page_id)
    }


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


def test_g5_runs_r0_and_r_best_on_c2_and_r_best_tiled_where_chosen(arms):
    assert arms("test", SCAN) == {
        "flag-a:R0:C2", "flag-a:R4:C2", "flag-a:R4:C2-tiled",
        "small-a:R0:C2", "small-a:R4:C2", "small-a:R4:C2-tiled",
        "flag-b:R0:C2", "flag-b:R2:C2", "grok:R0:C2", "grok:R3:C2",
    }  # fmt: skip


def test_cells_dropped_for_the_cap_leave_the_plan_in_drop_orders_order(arms):
    budget = plans.config("budget")
    budget["dropped"] = ["test:R1 paraphrases", "fable"]
    assert not any(":p" in a for a in arms("test")) and arms("fable") == set()
    budget["dropped"] = ["fable"]  # skips the first item
    with pytest.raises(ValueError, match="must start drop_order"):
        arms("test")


def test_freeze_names_every_value_still_tbd():
    frozen = {"models": {"m": {"expect": "TBD (B1)", "id": "m-1"}}, "budget": {"cap_usd": "TBD"},
              "dev_pages": {"pilot": ["a", "TBD"]}}  # fmt: skip
    assert list(plans._tbd(frozen)) == ["models.m.expect", "budget.cap_usd", "dev_pages.pilot[1]"]


def test_xais_pdf_route_runs_at_r0_only(arms):
    grok = {a for a in arms("test") if a.startswith("grok:") and ":p" not in a}
    assert grok == {"grok:R0:C1", "grok:R0:C2", "grok:R1:C2", "grok:R3:C2", "grok:R0:C1p"}


def test_the_ladder_picks_r_best_on_c2_then_tries_it_tiled_and_latency_times_r_best(arms):
    assert arms("ladder") == {f"small-a:R{i}:C2" for i in range(7)}
    assert arms("ladder-tiled") == {"small-a:R4:C2-tiled"}
    timed = {"flag-a:R4:C2", "small-a:R4:C2", "flag-b:R2:C2", "grok:R3:C2"}
    assert arms("latency", TEST) == arms("latency", SCAN) == timed  # G5 is in the sample too


def test_the_latency_sample_takes_every_test_set_in_proportion(monkeypatch):
    sizes = {"G0": 53, "G1": 73, "G2": 51, "G5": 50}
    pages = [{"page_id": f"{s}.d.p{i}", "set": s} for s, n in sizes.items() for i in range(n)]
    models, choices = {"m": {"role": "flagship", "provider": "a"}}, {"a": {"rbest": "R2"}}
    monkeypatch.setattr(plans, "config", {"models": models, "choices": choices}.__getitem__)
    monkeypatch.setattr(plans, "test_pages", lambda: [p for p in pages if p["set"] != "G5"])
    monkeypatch.setattr(plans, "g5_pages", lambda: [p for p in pages if p["set"] == "G5"])
    monkeypatch.setattr(plans, "_splits", lambda: {p["page_id"]: "test" for p in pages})
    monkeypatch.setattr(plans, "guard_test_pages", lambda pages: None)
    drawn = [i.page_id for i in plans.items("latency")]
    assert [sum(p.startswith(f"{s}.") for p in drawn) for s in sizes] == [7, 10, 7, 6]


def test_the_ablation_runs_low_effort_against_the_repeats_three_runs(arms):
    high = {f"small-a:R4:C2:r{n}" for n in (1, 2, 3)}
    assert arms("ablation") == high | {"small-a:R4:C2:low"}
    assert high <= arms("repeats")  # the same requests: the ablation reuses their answers
    assert plans.SHARED == ("repeats", "ablation")  # the ladder's R2 is sent with its rungs


def test_the_dev_draw_takes_the_ladders_repeats_and_canarys_pages_from_the_pilots(monkeypatch):
    pages = {s: [{"page_id": f"{s}.d.p{i}"} for i in range(40)] for s in ("G0", "G1")}
    monkeypatch.setattr(plans, "load_pages", lambda s, split=None: pages[s])
    monkeypatch.setattr(plans, "seed", lambda name: 1)
    drawn = plans.draw_dev()
    assert {k: len(v) for k, v in drawn.items()} == {"pilot": 30, "ladder": 20, "repeats": 20,
                                                     "canary": 10}  # fmt: skip
    assert all(set(v) <= set(drawn["pilot"]) for v in drawn.values())
