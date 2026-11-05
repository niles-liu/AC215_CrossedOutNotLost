import json
from collections import Counter

import pytest

from src.pipeline.common import StageError, sha256_file
from src.pipeline.hwg.data import writer_key
from src.pipeline.train import draw

RULE = {
    "seed": 5,
    "folds": 3,
    "gobo": {"calibration": 2, "strata": 2},
    "written": {"calibration": 1},
}
TRAIN = [f"gobo-{i}" for i in range(10)] + [f"written-{i:02d}" for i in range(5)]
REAL = {f"gobo-{i}": i for i in range(10)}  # gobo-i has i real strikes


def test_the_draw_holds_out_one_gobo_writer_per_stratum_and_deals_the_rest():
    got = draw.assign(REAL, TRAIN, RULE)
    cal, folds = got["calibration"], got["folds"]
    # the 5 with fewest real strikes form one stratum, the 5 with most the other
    assert sorted(REAL[w] // 5 for w in cal if w.startswith("gobo-")) == [0, 1]
    assert sum(w.startswith("written-") for w in cal) == 1
    dealt = [w for f in folds for w in f]
    assert sorted(cal + dealt, key=writer_key) == sorted(TRAIN, key=writer_key)
    assert len(set(cal + dealt)) == len(TRAIN)
    # each source dealt from fold 0: GoBo's 8 as 3/3/2, written's 4 as 2/1/1
    assert [sum(w.startswith("gobo-") for w in f) for f in folds] == [3, 3, 2]
    assert [sum(w.startswith("written-") for w in f) for f in folds] == [2, 1, 1]
    assert draw.assign(REAL, TRAIN, RULE) == got  # the seed fixes it
    assert draw.assign(REAL, TRAIN, {**RULE, "seed": 6}) != got


def test_strata_sort_gobo_by_real_strikes_into_blocks_as_near_equal_as_they_go():
    gobo = [f"gobo-{i}" for i in range(22)]
    real = {w: (7 * i) % 5 for i, w in enumerate(gobo)}
    blocks = draw.strata(gobo[::-1], real, 6)  # whatever order they come in
    assert [len(b) for b in blocks] == [3, 4, 4, 3, 4, 4]
    assert [w for b in blocks for w in b] == sorted(gobo, key=lambda w: (real[w], writer_key(w)))
    with pytest.raises(StageError, match="6 strata leave a block of 1 GoBo writers"):
        draw.strata(gobo[:11], real, 6)


def test_the_rule_needs_niless_seed_and_one_gobo_writer_per_stratum(tmp_path):
    path = tmp_path / "rule.toml"
    path.write_text("folds = 3\n[gobo]\ncalibration = 2\nstrata = 2\n[written]\ncalibration = 1\n")
    with pytest.raises(StageError, match="sets no seed"):
        draw.load_rule(path)
    path.write_text(
        "seed = 1\nfolds = 3\n[gobo]\ncalibration = 3\nstrata = 2\n[written]\ncalibration = 1\n"
    )
    with pytest.raises(StageError, match="one writer to calibration"):
        draw.load_rule(path)


@pytest.mark.skipif(not draw.HELDOUT.exists(), reason="drawn once, after its rule is committed")
def test_the_committed_draw_follows_from_its_rule_and_counts():
    held = json.loads(draw.HELDOUT.read_text(encoding="utf-8"))
    rule = draw.load_rule(draw.RULE)
    assert held["rule"] == rule
    assert held["rule_sha256"] == sha256_file(draw.RULE)
    assert held["split_sha256"] == sha256_file(draw.SPLIT)
    train = json.loads(draw.SPLIT.read_text(encoding="utf-8"))["writers"]["train"]
    assert set(held["gobo_real_strikes"]) == {w for w in train if w.startswith("gobo-")}
    assert held["writers"] == draw.assign(held["gobo_real_strikes"], train, rule)


@pytest.fixture
def drawn(hwg_out, tmp_path, monkeypatch):
    out, split = hwg_out
    monkeypatch.setattr(draw, "SPLIT", split)
    monkeypatch.setenv("GIT_COMMIT", "abc123")
    rule = tmp_path / "rule.toml"
    rule.write_text(
        "seed = 1\nfolds = 1\n[gobo]\ncalibration = 1\nstrata = 1\n[written]\ncalibration = 0\n"
    )
    return out, rule, tmp_path / "heldout.json"


def test_the_draw_is_written_once_from_hwgs_training_writers(drawn):
    out, rule, heldout = drawn
    got = draw.run(out, rule, heldout)
    assert json.loads(heldout.read_text(encoding="utf-8")) == got
    assert got["commit"] == "abc123"
    assert got["rule_sha256"] == sha256_file(rule)
    assert got["split_sha256"] == sha256_file(draw.SPLIT)
    train = json.loads(draw.SPLIT.read_text(encoding="utf-8"))["writers"]["train"]
    held = got["writers"]["calibration"] + [w for f in got["writers"]["folds"] for w in f]
    assert Counter(held) == Counter(train)
    assert got["writers"] == draw.assign(got["gobo_real_strikes"], train, got["rule"])
    with pytest.raises(StageError, match="drawn once"):
        draw.run(out, rule, heldout)


@pytest.mark.parametrize("commit", [None, "abc123-dirty"])
def test_the_draw_refuses_a_checkout_that_isnt_committed(commit, drawn, monkeypatch):
    out, rule, heldout = drawn
    monkeypatch.setattr(draw, "git_commit", lambda: commit)
    with pytest.raises(StageError, match="clean checkout"):
        draw.run(out, rule, heldout)
    assert not heldout.exists()


def test_the_draw_refuses_hwg_from_another_split_or_an_edited_crops_jsonl(drawn, tmp_path):
    out, rule, heldout = drawn
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    other = tmp_path / "hwg"
    (other / "train").mkdir(parents=True)
    crops = (out / "train" / "crops.jsonl").read_text(encoding="utf-8")
    (other / "train" / "crops.jsonl").write_text(crops + "\n", encoding="utf-8")
    (other / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(StageError, match="is not the one its manifest records"):
        draw.run(other, rule, heldout)
    manifest["params"]["split_sha256"] = "0" * 64
    (other / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(StageError, match="was not split by"):
        draw.run(other, rule, heldout)
    assert not heldout.exists()


def test_real_strikes_count_gobos_collected_strikes_only():
    rows = [
        {"writer": "gobo-1", "source": "gobo", "label": "struck"},
        {"writer": "gobo-1", "source": "synthetic", "label": "struck"},
        {"writer": "gobo-2", "source": "synthetic", "label": "struck"},
        {"writer": "written-00", "source": "written", "label": "struck"},
    ]
    assert draw.real_strikes(rows, ["gobo-1", "gobo-2", "written-00"]) == {"gobo-1": 1, "gobo-2": 0}
