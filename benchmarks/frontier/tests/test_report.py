"""The report's decisions on hand-made score rows: a claim's largest p and its insufficient-data
floors, R-best with its fallback, the image condition once C2-tiled has run, G2's strict subset
as a set of its own, and the calibration and the cascade."""

import math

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


def test_calibration_reads_each_side_alone_p_scan_over_every_word_and_both_together():
    where = {"page_id": "p1", "set": "G0", "cluster": "p1"}
    pscan = {"arm": "P-scan", **where, "probs": [[0, 0, 0.05], [1, 1, 0.95], [2, 0, 0.5],
                                                 [3, 1, None]]}  # fmt: skip
    model = {"arm": "m:R4:C2", **where, "probs": [[0, 0, 0.1], [1, 1, 0.7], [2, 0, None],
                                                  [3, 1, 0.2]]}  # fmt: skip
    blank = {"arm": "m:R5:C2", **where, "probs": [[0, 0, None], [1, 1, None]]}  # 0 to 100, say
    markdown = {"arm": "m:R2:C2", **where}  # no probabilities: left out
    summary, bins = report.calibration([pscan, model, blank, markdown])
    got = {(r["arm"], r["view"], r["side"]): r for r in summary}
    assert sorted(got) == [
        ("P-scan", "all", "P-scan"), ("P-scan", "own", "P-scan"),
        ("m:R4:C2", "own", "model"), ("m:R4:C2", "paired", "P-scan"),
        ("m:R4:C2", "paired", "model"), ("m:R5:C2", "own", "model"),
        ("m:R5:C2", "paired", "P-scan"), ("m:R5:C2", "paired", "model"),
    ]  # fmt: skip
    own = got[("m:R4:C2", "own", "model")]
    assert (own["words"], own["coverage"], own["struck_coverage"]) == (3, 0.75, 1.0)
    assert (own["ece"], own["brier"]) == pytest.approx((0.4, 0.74 / 3))
    mine = got[("P-scan", "own", "P-scan")]
    assert (mine["words"], mine["struck_coverage"], mine["ece"]) == (3, 0.5, pytest.approx(0.2))
    every = got[("P-scan", "all", "P-scan")]  # the word P-scan gave none counted at 0
    assert (every["words"], every["brier"]) == (4, pytest.approx(1.255 / 4))
    pair = got[("m:R4:C2", "paired", "model")]  # words 0 and 1: the model gave 2 none, P-scan 3
    assert pair["words"] == 2 and (pair["ece"], pair["brier"]) == pytest.approx((0.2, 0.05))
    theirs = got[("m:R4:C2", "paired", "P-scan")]
    assert (theirs["ece"], theirs["brier"]) == pytest.approx((0.05, 0.0025))
    assert pair["brier_gap"] == pytest.approx(0.0475) and pair["ece_lo"] is None  # one cluster
    empty = got[("m:R5:C2", "own", "model")]  # no usable probability: shown, not dropped
    assert (empty["words"], empty["coverage"]) == (0, 0.0) and math.isnan(empty["ece"])
    assert len({tuple(r) for r in summary}) == 1  # one set of columns, for the CSV
    mine = [(b["bin"], b["words"], b["struck_share"]) for b in bins
            if b["arm"] == "m:R4:C2" and b["view"] == "paired" and b["side"] == "model"]  # fmt: skip
    assert mine == [(0.1, 1, 0.0), (0.7, 1, 1.0)]


def test_calibration_intervals_come_from_six_clusters_and_bins_from_ten_words():
    rows = [{"arm": "P-scan", "page_id": f"p{i}", "set": "G0", "cluster": f"p{i}",
             "probs": [[0, 0, 0.2], [1, 1, 0.8]]} for i in range(6)]  # fmt: skip
    summary, bins = report.calibration(rows)
    own = next(r for r in summary if r["view"] == "own")
    assert own["clusters"] == 6 and own["brier"] == pytest.approx(0.04)
    assert (own["brier_lo"], own["brier_hi"]) == pytest.approx((0.04, 0.04))
    low = next(b for b in bins if b["view"] == "own" and b["bin"] == 0.2)
    assert (low["words"], low["read"]) == (6, False) and low["struck_lo"] == 0.0
    assert 0 < low["struck_hi"] < 0.5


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
    diagram, _ = report._calibrated([("c", 0, 1 - 0.9), ("c", 1, 1.0)])
    assert [b["bin"] for b in diagram] == [0.1, 0.9]  # 0.0999… is 0.1; 1.0 in the last bin


def test_an_empty_table_removes_the_csv_an_earlier_run_wrote(tmp_path):
    path = tmp_path / "cascade.csv"
    report._csv(path, [{"arm": "m", "pages": 1}])
    assert path.exists()
    report._csv(path, [])
    assert not path.exists()


def test_the_ablation_reads_low_against_the_high_runs_pooled_and_their_range(monkeypatch):
    def run(name: str, leaked: int, page: str = "p1", **extra) -> dict:
        return {"arm": f"m:R4:C2:{name}", "page_id": page, "set": "G0", "struck": 100,
                "struck_live": leaked, "struck_marked": 100 - leaked, "live": 100,
                "live_live": 100, "failed": False, "status": "ok", "cost_usd": 0.01,
                **extra}  # fmt: skip

    rows = [run("r1", 10), run("r2", 20), run("r3", 30), run("low", 40)]
    rows += [run(n, 0, "p2") for n in ("r1", "r2", "r3")]
    rows += [run("low", 100, "p2", failed=True, status="length")]  # low ran out on p2
    monkeypatch.setattr(report, "scores", lambda stage: rows)
    models = {"m": {"role": "ladder", "provider": "a"}}
    monkeypatch.setattr(report, "config", {"models": models}.__getitem__)
    monkeypatch.setattr(report.plans, "choice", lambda provider, key: "R4")
    out = report.ablation()["m"]
    assert (out["pages"], out["low"]["leakage"]) == (2, 0.7)  # the failure counted, worst case
    assert out["failures"] == {"m:R4:C2:r1": {}, "m:R4:C2:r2": {}, "m:R4:C2:r3": {},
                               "m:R4:C2:low": {"length": 1}}  # fmt: skip
    alone = out["without_failures"]  # p1 alone
    assert (alone["pages"], alone["low"]["leakage"]) == (1, 0.4)
    assert alone["high"]["leakage"] == pytest.approx(0.2)
    assert alone["high_range"]["leakage"] == [0.1, 0.3]
    assert alone["low_minus_high"]["leakage"] == pytest.approx(0.2)
    assert alone["low"]["usd_per_1000"] == pytest.approx(10.0)
    # p1 (10, 20, 30 | 40) and p2 (0, 0, 0 | 100): low's total, 140, is the highest of 16
    assert out["p"]["leakage"] == pytest.approx(2 / 16) and alone["p"]["over_marked"] == 1.0
    rows.pop(0)  # a run without its page is fine; a run without any score is not
    assert report.ablation()["m"]["pages"] == 1
    rows[:] = [r for r in rows if r["arm"] != "m:R4:C2:r2"]
    with pytest.raises(ValueError, match="no scores for m:R4:C2:r2"):
        report.ablation()
    rows.append(run("r2", 0) | {"partial": True})
    with pytest.raises(ValueError, match="--partial"):
        report.ablation()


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
    assert row["p"]["live_marked"] is None  # no live text on these pages: that count untested
    for r in runs[4]:  # the end run marks live words too: drift either way
        r |= {"live": 100, "live_marked": 5}
    for r in (r for n in (1, 2, 3) for r in runs[n]):
        r |= {"live": 100, "live_marked": 0}
    assert report.canary()[0]["drift"] is True
    runs[4] = []  # not run yet: untested, not "no drift"
    assert report.canary()[0]["drift"] is None
    runs[4] = run(end) + [{"page_id": "p0", "partial": True, "arm": "x", "model": "x"}]
    with pytest.raises(ValueError, match="--partial"):
        report.canary()
