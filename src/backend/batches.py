"""A batch's review items and export, from its saved detection results; no storage here."""

import copy
import csv
import io
import re
from collections import Counter
from typing import Any

from model.review import Decision, ExportRow, ReviewItem

_PLAIN_NUMBER = re.compile(r"[+-]?\d+(\.\d+)?")


def items_for_file(batch_id: str, name: str, first_page: int, result: dict[str, Any]) -> list[dict]:
    """One saved item per struck record, in record order, so item and record line up on export."""
    flags: Counter[int] = Counter()
    items = []
    for record, w in enumerate(result["words"]):
        page = first_page + w["page"]
        flags[page] += 1
        verdict = w.get("verdict", "struck" if w["final"] else "clean")
        item = ReviewItem(
            id=f"p{page}-w{flags[page]}",
            batchId=batch_id,
            file=name,
            page=page,
            text=w["text"],
            chars=w["chars"],
            partial=w["partial"],
            bbox_frac=w["bbox_frac"],
            confidence=w.get("cnn_prob"),
            detector="not_struck" if verdict == "clean" else verdict,
            decisions=[],
        )
        items.append({"item": item.model_dump(), "record": record, "final": w["final"]})
    return items


def manual_items(batch_id: str, name: str, first_page: int, pages: int) -> list[dict]:
    """A page the package is not run on is one unsure item covering the page, for a reviewer to
    transcribe in its decision's value."""
    return [
        {
            "item": ReviewItem(
                id=f"p{page}-w1",
                batchId=batch_id,
                file=name,
                page=page,
                text="",
                chars="",
                partial=False,
                bbox_frac=(0.0, 0.0, 1.0, 1.0),
                confidence=None,
                detector="unsure",
                decisions=[],
            ).model_dump(),
            "record": None,
            "final": False,
        }
        for page in range(first_page, first_page + pages)
    ]


def latest(decisions: list[Decision]) -> Decision | None:
    return max(decisions, key=lambda d: d.at, default=None)


def export_rows(items: list[ReviewItem], finals: list[bool]) -> list[ExportRow]:
    rows = []
    for item, final in zip(items, finals):
        d = latest(item.decisions)
        rows.append(
            ExportRow(
                file=item.file,
                page=item.page,
                text=item.text,
                chars=item.chars,
                final=d.verdict if d else ("struck" if final else "not_struck"),
                value=d.value if d else item.text,
                decidedBy=d.reviewer if d else "detector",
                at=d.at if d else None,
            )
        )
    return rows


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    # A spreadsheet runs a cell starting with these as a formula.
    if text[:1] in ("=", "+", "-", "@", "\t", "\r") and not _PLAIN_NUMBER.fullmatch(text):
        return "'" + text
    return text


def to_csv(rows: list[ExportRow]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(ExportRow.model_fields)
    for row in rows:
        writer.writerow(_cell(v) for v in row.model_dump(mode="json").values())
    return out.getvalue()


def reviewed_text(result: dict[str, Any], rows: dict[int, ExportRow]) -> dict[str, Any]:
    """render_text with each record's reviewed call; rows maps a record's index to its row."""
    import pdf_strikethrough as st

    result = copy.deepcopy(result)
    words = result["words"]
    for record, row in rows.items():
        w = words[record]
        w["final"] = row.final == "struck"
        if row.value != w["text"]:
            w.update(text=row.value, chars=row.value, char_span=(0, len(row.value)), partial=False)
            for page in result["page_words"]:
                for pw in page["words"]:
                    if pw["record"] == record:
                        pw["text"] = row.value
    return st.render_text(result, words)
