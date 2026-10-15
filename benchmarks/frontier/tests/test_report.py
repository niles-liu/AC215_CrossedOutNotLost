"""The report's decisions on hand-made score rows: a claim's largest p and its insufficient-data
floors, R-best with its fallback, the image condition once C2-tiled has run, and G2's strict
subset as a set of its own."""

import pytest

from bench import report


def test_a_claim_takes_its_largest_p_and_reads_insufficient_under_the_floors():
    tests = [{"p": 0.01, "struck": 500, "clusters": 9}, {"p": 0.04, "struck": 300, "clusters": 7}]
    c = report.claim(1, "x", "G0", tests)
    assert (c["p"], c["struck"], c["clusters"], c["insufficient"]) == (0.04, 300, 7, False)
    for struck, clusters in ((199, 9), (500, 5)):
        test = {"p": 0.01, "struck": struck, "clusters": clusters}
        assert report.claim(1, "x", "G0", [test])["insufficient"]


def row(rung: str, unmarked: int, over: int = 0, input_: str = "C2") -> dict:
    """One page: 100 struck sub-tokens, `unmarked` of them left live; 100 live, `over` marked."""
    return {"model": "m", "rung": rung, "input": input_, "page_id": "p1", "struck": 100,
            "struck_live": unmarked, "struck_absent": 0, "struck_marked": 100 - unmarked,
            "live": 100, "live_marked": over, "live_absent": 0, "live_live": 100 - over,
            "cost_usd": 0.01, "priced": True}  # fmt: skip


@pytest.fixture
def ladder(monkeypatch, tmp_path):
    rows: list[dict] = []
    monkeypatch.setattr(report, "RUNS", tmp_path)
    monkeypatch.setattr(report, "scores", lambda stage: rows)
    models = {"m": {"role": "ladder", "provider": "a"}}
    monkeypatch.setattr(report, "config", {"models": models}.__getitem__)
    return rows


def test_r_best_marks_most_within_a_point_of_r0s_over_deletion(ladder):
    ladder += [row("R0", 90), row("R2", 30), row("R3", 10, over=2), row("R4", 20, over=1),
               row("R5", 50), row("R6", 40)]  # fmt: skip
    out = report.rbest()["a"]  # R3 marks most, but 2 points above R0: out
    assert (out["rbest"], out["runner_up"], out["fallback"]) == ("R4", "R2", False)
    assert out["image"] is None  # until C2-tiled has run


def test_with_no_rung_within_the_limits_r_best_is_the_nearest_and_alone(ladder):
    ladder += [row("R0", 90)] + [row(f"R{i}", 10 * i, over=5 + i) for i in range(2, 7)]
    out = report.rbest()["a"]
    assert (out["rbest"], out["runner_up"], out["fallback"], out["eligible"]) == (
        "R2", None, True, [],
    )  # fmt: skip


def test_the_image_condition_is_chosen_once_c2_tiled_has_run(ladder):
    ladder += [row("R0", 90), row("R2", 30), row("R2", 20, input_="C2-tiled")]
    assert report.rbest()["a"]["image"] == "C2-tiled"


def test_g2s_strict_bills_are_a_set_of_their_own_and_partial_scores_are_refused(monkeypatch):
    rows = [{"set": "G2", "strict": True, "page_id": "a"},
            {"set": "G2", "strict": False, "page_id": "b"},
            {"set": "G0", "page_id": "c"}]  # fmt: skip
    monkeypatch.setattr(report, "read_jsonl", lambda path: rows)
    got = [(r["set"], r["page_id"]) for r in report.scores("test")]
    assert got == [("G2", "a"), ("G2", "b"), ("G0", "c"), ("G2-strict", "a")]
    rows.append({"set": "G0", "page_id": "d", "partial": True})
    with pytest.raises(ValueError, match="--partial"):
        report.endpoints("test")
