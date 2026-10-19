from src.pipeline.evaluate.metrics import per_page, summarize


def test_summarize_splits_the_scores_by_the_shipped_band():
    s = summarize([0.0, 0.0005, 0.5, 0.9, 0.9995, None], p_lo=0.15, p_hi=0.85)
    assert (s["n_cells"], s["n_scored"], s["n_unscorable"]) == (6, 5, 1)
    assert s["share_saturated_high"] == 0.2
    assert s["share_saturated_low"] == 0.4
    assert (s["share_struck"], s["share_unsure"], s["share_clean"]) == (0.4, 0.2, 0.4)
    assert s["n_struck"] == 2
    assert sum(s["histogram"]["counts"]) == 5


def test_summarize_with_nothing_scored():
    s = summarize([None], p_lo=0.15, p_hi=0.85)
    assert s["n_scored"] == 0 and s["share_struck"] == 0.0
    assert s["quantiles"]["0.5"] is None


def test_per_page_counts_flags_at_the_threshold():
    scores = [
        {"page": "a", "p": 0.9},
        {"page": "a", "p": 0.1},
        {"page": "b", "p": None},
        {"page": "b", "p": 0.85},
    ]
    assert per_page(scores, p_hi=0.85) == {
        "a": {"cells": 2, "flagged": 1},
        "b": {"cells": 2, "flagged": 1},
    }
