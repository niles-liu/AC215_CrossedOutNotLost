"""The shared guards and files: no test page before prereg-2, and JSONL that survives a killed
write (an unfinished last line is skipped, then cut before the next record goes on)."""

import json

import pytest

from bench import common


def test_test_pages_stay_locked_until_the_prereg_2_tag(monkeypatch):
    pages = [{"split": "dev"}, {"split": "test"}]
    common.guard_test_pages(pages[:1])  # dev pages are never locked
    for tags in ([], ["prereg-1"]):
        monkeypatch.setattr(common, "tags_in_force", lambda tags=tags: tags)
        with pytest.raises(PermissionError, match="prereg-2"):
            common.guard_test_pages(pages)
    monkeypatch.setattr(common, "tags_in_force", lambda: ["prereg-1", "prereg-2"])
    common.guard_test_pages(pages)


def test_an_unfinished_last_line_is_skipped_then_cut(tmp_path, capsys):
    path = tmp_path / "x.jsonl"
    path.write_bytes(b'{"n": 1}\n{"n": 2, "te')  # a write killed mid-line
    assert common.read_jsonl(path) == [{"n": 1}]
    assert "unfinished last line" in capsys.readouterr().err
    common.append_jsonl(path, {"n": 3})
    assert path.read_bytes().decode().splitlines() == [json.dumps({"n": 1}), json.dumps({"n": 3})]


def test_a_damaged_line_before_the_last_is_an_error(tmp_path):
    path = tmp_path / "x.jsonl"
    path.write_bytes(b'{"n": 1}\n{"n": \n{"n": 3}\n')
    with pytest.raises(json.JSONDecodeError):
        common.read_jsonl(path)
