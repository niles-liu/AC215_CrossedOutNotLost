"""The pydantic models and src/frontend/src/types.ts describe one wire format; this keeps them
in step, key for key, so a renamed field fails here rather than as undefined in the UI."""

import re
import types
import typing
from pathlib import Path

from pydantic import BaseModel

from model import detect, metrics, review
from src.backend.app import UPLOAD_CONTENT_TYPES

FRONTEND = Path(__file__).resolve().parents[1] / "src" / "frontend" / "src"
TYPES_TS = (FRONTEND / "types.ts").read_text()

MODELS: dict[str, type[BaseModel]] = {
    "BenchmarkSet": metrics.BenchmarkSet,
    "ModelMetrics": metrics.ModelMetrics,
    "BenchmarkResponse": metrics.BenchmarkResponse,
    "Batch": review.Batch,
    "ReviewItem": review.ReviewItem,
    "DecisionIn": review.DecisionIn,
    "ExportRow": review.ExportRow,
    "Decision": review.Decision,
    "StruckWord": detect.StruckWord,
    "Passage": detect.Passage,
    "DetectResult": detect.DetectResult,
}


def _interfaces() -> dict[str, dict[str, tuple[bool, str]]]:
    """Each interface's fields, in order, as name -> (optional, TS type)."""
    found = {}
    for name, body in re.findall(r"export interface (\w+) \{(.*?)\n\}", TYPES_TS, re.S):
        fields = re.findall(r"^\s*(\w+)(\??):\s*(.+?);\s*$", body, re.M)
        found[name] = {field: (opt == "?", ts_type) for field, opt, ts_type in fields}
    return found


def _ts_literals(ts_type: str) -> set[str] | None:
    if ts_type.startswith("(") and ts_type.endswith(")[]"):
        ts_type = ts_type[1:-3]
    parts = [p.strip() for p in ts_type.split("|")]
    parts = [p for p in parts if p not in ("null", "undefined")]
    if parts and all(re.fullmatch(r'"[^"]*"', p) for p in parts):
        return {p.strip('"') for p in parts}
    return None


def _py_literals(annotation) -> set[str]:
    if typing.get_origin(annotation) is list:
        [item] = typing.get_args(annotation)
        return _py_literals(item)
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(annotation) if a is not type(None)]
        return set().union(*(_py_literals(a) for a in args))
    return set(typing.get_args(annotation))


def test_every_wire_interface_has_a_model():
    assert set(_interfaces()) == set(MODELS), "add the model to MODELS, or the type to types.ts"


def test_fields_match_key_for_key():
    for name, fields in _interfaces().items():
        assert list(fields) == list(MODELS[name].model_fields), name


def test_optional_fields_match():
    for name, fields in _interfaces().items():
        optional_ts = {f for f, (optional, _) in fields.items() if optional}
        optional_py = {f for f, info in MODELS[name].model_fields.items() if not info.is_required()}
        assert optional_ts == optional_py, name


def test_string_unions_match():
    for name, fields in _interfaces().items():
        for field, (_, ts_type) in fields.items():
            values = _ts_literals(ts_type)
            if values is not None:
                annotation = MODELS[name].model_fields[field].annotation
                assert values == _py_literals(annotation), f"{name}.{field}"


def test_nullable_fields_match():
    for name, fields in _interfaces().items():
        for field, (_, ts_type) in fields.items():
            ts_nullable = "null" in (p.strip() for p in ts_type.split("|"))
            annotation = MODELS[name].model_fields[field].annotation
            assert ts_nullable == (type(None) in typing.get_args(annotation)), f"{name}.{field}"


def test_lists_of_models_match():
    for name, fields in _interfaces().items():
        for field, (_, ts_type) in fields.items():
            annotation = MODELS[name].model_fields[field].annotation
            if typing.get_origin(annotation) is list:
                [item] = typing.get_args(annotation)
                if isinstance(item, type) and issubclass(item, BaseModel):
                    assert ts_type == f"{item.__name__}[]", f"{name}.{field}"


def test_verdict_values_match():
    union = re.search(r"export type Verdict = (.+?);", TYPES_TS)
    assert union
    assert _ts_literals(union.group(1)) == set(typing.get_args(review.Verdict))


def test_upload_accepts_what_the_dashboard_offers():
    dashboard = (FRONTEND / "BatchDashboard.tsx").read_text()
    accepted = re.search(r"const ACCEPTED = \[(.*?)\]", dashboard, re.S)
    assert accepted
    assert set(re.findall(r'"([^"]+)"', accepted.group(1))) == set(UPLOAD_CONTENT_TYPES)
