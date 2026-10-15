"""The report's decisions on hand-made score rows: a claim's largest p and its insufficient-data
floors, R-best with its fallback, the image condition once C2-tiled has run, G2's strict subset
as a set of its own, and the calibration and the cascade."""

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


def test_calibration_compares_each_side_over_the_words_both_scored():
    pscan = {"arm": "P-scan", "page_id": "p1", "set": "G0",
             "probs": [[0, 0, 0.05], [1, 1, 0.95], [2, 0, 0.5]]}  # fmt: skip
    model = {"arm": "m:R4:C2", "page_id": "p1", "set": "G0",
             "probs": [[0, 0, 0.1], [1, 1, 0.7], [3, 0, 0.2]]}  # fmt: skip
    markdown = {"arm": "m:R2:C2", "page_id": "p1", "set": "G0"}  # no probabilities: left out
    (row,), bins = report.calibration([pscan, model, markdown])
    assert row["words"] == 2  # words 0 and 1: P-scan gave no 3, the model no 2
    assert (row["ece"], row["brier"]) == pytest.approx((0.2, 0.05))
    assert (row["p_scan_ece"], row["p_scan_brier"]) == pytest.approx((0.05, 0.0025))
    mine = [(b["bin"], b["words"], b["struck_share"]) for b in bins if b["side"] == "model"]
    assert mine == [(0.1, 1, 0.0), (0.7, 1, 1.0)]


def test_the_cascade_pairs_each_model_with_p_scan_on_its_uncertain_words():
    theirs = {"struck": 2, "struck_live": 2, "live": 3, "live_live": 3}
    page = {"struck": 10, "struck_live": 4, "struck_marked": 6, "live": 100, "live_live": 100}
    pscan = {"arm": "P-scan", "page_id": "p1", "set": "G0", **page,
             "subsets": {"uncertain": theirs}}  # fmt: skip
    model = {"arm": "m:R0:C2", "page_id": "p1", "set": "G0",
             "subsets": {"uncertain": {"struck": 2, "struck_marked": 1, "struck_live": 1,
                                       "live": 3, "live_marked": 1, "live_live": 2}}}  # fmt: skip
    calm = {"page_id": "p2", "subsets": {"uncertain": {}}}  # nothing uncertain on p2
    elsewhere = model | {"page_id": "p3"}  # P-scan has no row for p3: left out
    (row,) = report.cascade([pscan, pscan | calm, model, model | calm, elsewhere])
    assert (row["pages"], row["struck"], row["live"]) == (1, 2, 3)
    assert (row["leakage"], row["p_scan_leakage"]) == (0.5, 1.0)
    assert (row["over_marked"], row["p_scan_over_marked"]) == pytest.approx((1 / 3, 0.0))
    # whole pages: the model answers the uncertain words and P-scan the rest (on p2, all of it)
    assert row["cascade_page_leakage"] == pytest.approx(7 / 20)  # (4 - 2 + 1) + 4, of 10 + 10
    assert row["p_scan_page_leakage"] == pytest.approx(8 / 20)
    assert row["cascade_page_over_marked"] == pytest.approx(1 / 200)
    assert report.cascade([pscan | calm, model | calm]) == []  # no all-NaN row


def test_reliability_bins_take_the_tenth_a_probability_names():
    diagram, _, _ = report._reliability([(0, 1 - 0.9), (1, 1.0)])
    assert [b["bin"] for b in diagram] == [0.1, 0.9]  # 0.0999… is 0.1; 1.0 in the last bin


def test_an_empty_table_removes_the_csv_an_earlier_run_wrote(tmp_path):
    path = tmp_path / "cascade.csv"
    report._csv(path, [{"arm": "m", "pages": 1}])
    assert path.exists()
    report._csv(path, [])
    assert not path.exists()


def test_the_ablation_reads_low_against_the_high_runs_pooled_and_their_range(monkeypatch):
    def run(name: str, leaked: int) -> dict:
        return {"arm": f"m:R4:C2:{name}", "page_id": "p1", "set": "G0", "struck": 100,
                "struck_live": leaked, "struck_marked": 100 - leaked, "live": 100,
                "live_live": 100}  # fmt: skip

    rows = [run("r1", 10), run("r2", 20), run("r3", 30), run("low", 40)]
    monkeypatch.setattr(report, "scores", lambda stage: rows)
    models = {"m": {"role": "ladder", "provider": "a"}}
    monkeypatch.setattr(report, "config", {"models": models}.__getitem__)
    monkeypatch.setattr(report.plans, "choice", lambda provider, key: "R4")
    out = report.ablation()["m"]
    assert (out["pages"], out["low"]["leakage"]) == (1, 0.4)
    assert out["high"]["leakage"] == pytest.approx(0.2)
    assert out["high_range"]["leakage"] == [0.1, 0.3]
    assert out["low_minus_high"]["leakage"] == pytest.approx(0.2)


@pytest.mark.parametrize("end, drift", [
    ([1] * 10, False),  # as at the start
    ([1] * 9 + [2], False),  # outside the start runs' range, which alone is no drift
    ([5] * 10, True),  # every page leaks more
])  # fmt: skip
def test_the_canary_tests_the_end_run_against_the_start_runs_page_by_page(
    monkeypatch, tmp_path, end, drift
):
    def run(leaked: list[int]) -> list[dict]:
        return [{"arm": "m:R0:C2", "model": "m", "page_id": f"p{i}", "struck": 10,
                 "struck_live": x, "struck_marked": 10 - x}
                for i, x in enumerate(leaked)]  # fmt: skip

    runs = {1: run([1] * 10), 2: run([1] * 10), 3: run([1] * 10), 4: run(end)}
    for n in runs:
        (tmp_path / f"canary-{n}").mkdir()
        (tmp_path / f"canary-{n}" / "scores.jsonl").write_text("", encoding="utf-8")
    monkeypatch.setattr(report, "RUNS", tmp_path)
    monkeypatch.setattr(report, "scores", lambda stage: runs[int(stage.split("-")[1])])
    (row,) = report.canary()
    assert row["drift"] is drift and row["pages"] == 10
