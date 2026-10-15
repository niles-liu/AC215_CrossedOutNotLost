"""The audit: G2's span check, the post-test relabel, the item pages, and the labels coming back
(κ, missing and blank answers, disagreements, corrections)."""

import csv
import json

import pytest

from bench import audit, g1
from bench.score import Token


def w(text, y, x=0.1, struck=False, masked=False):
    return {"text": text, "bbox": [x, y - 0.005, x + 0.05, y + 0.005], "line": [0, round(y * 100)],
            "struck": [[0, len(text)]] if struck else [], "masked": masked, "furniture": False}  # fmt: skip


def test_g2_spans_follow_printed_lines_and_put_boundaries_first(monkeypatch):
    words = [
        w("a", 0.1), w("b", 0.1, 0.2, True), w("c", 0.1, 0.3, True),  # a boundary at its start
        w("d", 0.2, struck=True), w("‘‘;", 0.2, 0.2), w("e", 0.2, 0.3, True),  # ‘‘; passed over
        w("f", 0.3, struck=True),
        w("g", 0.4, struck=True), w("h", 0.4, 0.2, masked=True),
    ]  # fmt: skip
    words[5]["line"] = [9, 9]  # PyMuPDF split the printed line: still one span
    monkeypatch.setattr(audit, "load_pages", lambda *s, **k: [{"page_id": "P", "words": words}])
    spans = audit.g2_items(n=4)
    assert spans[0]["words"] == [1, 2] and spans[0]["neighbours"] == [0]
    assert sorted(s["words"] for s in spans[1:]) == [[3, 5], [6], [7]]
    assert all(not s["neighbours"] for s in spans[1:])
    with pytest.raises(ValueError, match="fewer than"):
        audit.g2_items(n=5)


def test_a_relabel_needs_three_flagships_and_ignores_failed_pages(monkeypatch):
    page = {"page_id": "G1.d.p0", "words": [w("abcdef", 0.1), w("ok", 0.1, 0.3)]}
    page["words"][0]["struck"] = [[2, 4]]
    models = {f"m{k}": {"provider": f"p{k}", "role": "flagship"} for k in range(4)}
    monkeypatch.setattr(audit, "config", {"models": models}.__getitem__)
    monkeypatch.setattr(audit.plans, "choice", lambda prov, key: "R3" if key == "rbest" else "C2")
    monkeypatch.setattr(audit, "load_pages", lambda *s, **k: [page])

    def out(k: int, tokens: list[Token]) -> dict:
        return {"arm": f"m{k}:R3:C2", "page_id": page["page_id"], "tokens": tokens}

    whole = [Token("abcdef", [True] * 6), Token("ok", [False] * 2)]  # two sub-tokens over-deleted
    outputs = [out(0, whole), out(1, whole)]
    monkeypatch.setattr(audit.harness, "outputs", lambda stage: outputs)
    assert audit.relabel_items() == []  # two arms, though four disputed sub-tokens
    outputs.append(out(2, whole))
    assert audit.relabel_items() == [{"page_id": "G1.d.p0", "words": [0], "kind": "g1-relabel"}]
    outputs[:] = [out(k, []) for k in range(4)]
    assert audit.relabel_items() == []  # empty answers fail; they dispute nothing


def test_g5_is_outside_the_audit(monkeypatch):
    page = {"page_id": "G0.d.p0", "words": [w("gone", 0.1, struck=True), w("kept", 0.1, 0.3)]}
    monkeypatch.setattr(audit, "load_pages", lambda *s, **k: [page])  # G0–G2 only
    leak = [Token("gone", [False] * 4), Token("kept", [False] * 4)]
    outputs = [{"arm": "P-scan", "page_id": pid, "tokens": leak}
               for pid in (page["page_id"], "G5.0001-001.p0")]  # fmt: skip
    monkeypatch.setattr(audit.harness, "outputs", lambda stage: outputs)
    pool = audit.disagreements("test")
    assert [x["page_id"] for x in pool[("P-scan", "leak")]] == ["G0.d.p0"]


def test_question_three_names_the_part_of_the_word_it_is_about(monkeypatch):
    monkeypatch.setattr(audit, "_crop", lambda pid, boxes, colors: "x")
    page = {"words": [w("semi-monthly", 0.1)]}
    item = {"item_id": "i001", "page_id": "P", "words": [0], "span": [0, 5], "kind": "leak",
            "outcome": "live", "output": "semi-monthly"}  # fmt: skip
    assert "The scorer read “semi-” as <b>live</b>" in audit._item_html(item, {"P": page})
    item["span"] = [0, 12]  # the whole word
    assert "The scorer read this as <b>live</b>" in audit._item_html(item, {"P": page})


def test_a_span_is_boxed_blue_and_its_neighbours_orange(monkeypatch):
    seen = []
    monkeypatch.setattr(audit, "_crop", lambda pid, boxes, colors: seen.append(colors) or "x")
    page = {"words": [w("a", 0.1), w("b", 0.1, 0.2, True), w("c", 0.1, 0.3)]}
    item = {"item_id": "i001", "page_id": "P", "words": [1], "neighbours": [0, 2],
            "kind": "g2-span"}  # fmt: skip
    audit._item_html(item, {"P": page}, q1_only=True)
    assert seen == [[audit.BLUE, audit.ORANGE, audit.ORANGE]]


FIELDS = ("annotator", "item_id", "q1", "chars", "q2", "q3")


def write_csv(path, who, labels, fields=FIELDS):
    """labels: item -> (q1, chars, q2, q3), as far as `fields` reach."""
    with path.open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(fields)
        for item, row in labels.items():
            out.writerow([who, item, *row][: len(fields)])


@pytest.fixture
def folder(tmp_path, monkeypatch):
    key = [
        {"item_id": "i001", "kind": "leak", "page_id": "P", "words": [0], "annotators": "AB"},
        {"item_id": "i002", "kind": "hallucination", "page_id": "P", "words": [],
         "annotators": "AB"},
        {"item_id": "i003", "kind": "g1-struck", "page_id": "P", "words": [1], "annotators": "A"},
        {"item_id": "i004", "kind": "g1-relabel", "page_id": "P", "words": [2], "annotators": "AB"},
        {"item_id": "i005", "kind": "over-deletion", "page_id": "P", "words": [3],
         "annotators": "AB"},
        {"item_id": "i006", "kind": "g1-live", "page_id": "P", "words": [4], "annotators": "B"},
        {"item_id": "i007", "kind": "g1-relabel", "page_id": "P", "words": [5], "annotators": "AB"},
        {"item_id": "i008", "kind": "leak", "page_id": "P", "words": [6], "annotators": "AB"},
    ]  # fmt: skip
    (tmp_path / "key.jsonl").write_text("".join(json.dumps(k) + "\n" for k in key), "utf-8")
    words = [w(t, 0.1) for t in ("a", "b", "semi-", "d", "e", "abcdef", "g")]
    monkeypatch.setattr(audit, "load_pages", lambda *s, **k: [{"page_id": "P", "words": words}])
    monkeypatch.setattr(g1, "CORRECTIONS", tmp_path / "G1-corrections.jsonl")
    a = {"i001": ("struck", "", "yes", "yes"), "i002": ("", "", "", "no"), "i003": ("", "", "", ""),
         "i004": ("struck", "semi-", "", ""), "i005": ("struck", "", "", ""),
         "i007": ("struck", "cd", "", ""), "i008": ("struck", "", "", "")}  # fmt: skip
    b = {"i001": ("struck", "", "no", "yes"), "i002": ("", "", "", "yes"),
         "i004": ("struck", "", "", ""), "i005": ("not struck", "", "", ""),
         "i006": ("cannot tell", "", "", ""), "i007": ("struck", "cd", "", "")}  # fmt: skip
    write_csv(tmp_path / "A.csv", "A", a)
    write_csv(tmp_path / "B.csv", "B", b)
    return tmp_path


def test_ingest_counts_kappa_on_question_one_and_lists_what_needs_a_person(folder):
    out = audit.ingest(folder, [folder / "A.csv", folder / "B.csv"])
    assert out["shared"] == 4  # i001, i004, i005, i007: not the hallucination item left blank
    assert out["missing"] == ["i008"]  # assigned to both, returned by A only
    assert out["q1_blank"] == ["i003"]
    assert out["q1_disagree"] == ["i004", "i005"]  # i004: the struck characters differ
    assert out["scorer_no"] == ["i002"] and out["ground_truth_no"] == ["i001"]
    assert out["g1-live_cannot_tell"] == 1 and "g1-live_error_rate" not in out
    assert out["corrections"].startswith("not written") and not g1.CORRECTIONS.exists()


def test_corrections_are_written_once_every_relabel_item_is_decided(folder):
    files = [folder / "A.csv", folder / "B.csv"]
    write_csv(folder / "adj.csv", "", {"i004": ("struck",)}, fields=FIELDS[:3])
    with pytest.raises(ValueError, match="chars"):  # an adjudication must give the characters
        audit.ingest(folder, files, folder / "adj.csv")
    write_csv(folder / "adj.csv", "", {"i004": ("struck", "semi")}, fields=FIELDS[:4])
    out = audit.ingest(folder, files, folder / "adj.csv")
    assert "i004" not in out["q1_disagree"]
    fixes = [json.loads(x) for x in g1.CORRECTIONS.read_text(encoding="utf-8").splitlines()]
    assert fixes == [
        {"page_id": "P", "word": 2, "text": "semi-", "label": "struck", "chars": "semi"},
        {"page_id": "P", "word": 5, "text": "abcdef", "label": "struck", "chars": "cd"},
    ]  # fmt: skip


def test_struck_characters_not_in_the_word_write_no_corrections(folder):
    write_csv(folder / "adj.csv", "", {"i004": ("struck", "Semi")}, fields=FIELDS[:4])
    out = audit.ingest(folder, [folder / "A.csv", folder / "B.csv"], folder / "adj.csv")
    assert out["corrections"].startswith("not written: struck characters")
    assert not g1.CORRECTIONS.exists()
