import io

import pytest

from src.backend.storage import GcsStorage, LocalStorage, make_storage


def test_put_and_get(tmp_path):
    s = LocalStorage(tmp_path)
    s.put("a/b.bin", b"hello", "application/octet-stream")
    assert s.get("a/b.bin") == b"hello"


def test_get_missing_raises_key_error(tmp_path):
    s = LocalStorage(tmp_path)
    with pytest.raises(KeyError):
        s.get("no/such/key")


def test_delete_removes_a_key_and_ignores_a_missing_one(tmp_path):
    s = LocalStorage(tmp_path)
    s.put("a/b.bin", b"hello", "application/octet-stream")
    s.delete("a/b.bin")
    s.delete("a/b.bin")
    with pytest.raises(KeyError):
        s.get("a/b.bin")


def test_put_json_and_get_json(tmp_path):
    s = LocalStorage(tmp_path)
    s.put_json("data.json", {"x": 1})
    assert s.get_json("data.json") == {"x": 1}


def test_list_prefix(tmp_path):
    s = LocalStorage(tmp_path)
    s.put("uploads/a/1.png", b"", "image/png")
    s.put("uploads/a/2.png", b"", "image/png")
    s.put("uploads/b/3.png", b"", "image/png")
    s.put("other/4.png", b"", "image/png")
    assert s.list_prefix("uploads/a/") == ["uploads/a/1.png", "uploads/a/2.png"]
    assert s.list_prefix("uploads/") == [
        "uploads/a/1.png",
        "uploads/a/2.png",
        "uploads/b/3.png",
    ]


def test_put_creates_nested_directories(tmp_path):
    s = LocalStorage(tmp_path)
    s.put("a/b/c/d.bin", b"deep", "application/octet-stream")
    assert (tmp_path / "a" / "b" / "c" / "d.bin").read_bytes() == b"deep"


def test_put_file_copies_from_the_start(tmp_path):
    s = LocalStorage(tmp_path)
    f = io.BytesIO(b"scan bytes")
    f.read()
    s.put_file("a/b.png", f, "image/png")
    assert s.get("a/b.png") == b"scan bytes"


def test_keys_cannot_escape_the_root(tmp_path):
    s = LocalStorage(tmp_path / "root")
    outside = tmp_path / "outside.bin"
    for key in ("../outside.bin", "a/../../outside.bin", str(outside)):
        with pytest.raises(KeyError):
            s.put(key, b"x", "application/octet-stream")
        with pytest.raises(KeyError):
            s.put_file(key, io.BytesIO(b"x"), "application/octet-stream")
        with pytest.raises(KeyError):
            s.get(key)
    assert not outside.exists()
    assert s.list_prefix("../") == []


def test_a_write_leaves_only_the_object(tmp_path):
    s = LocalStorage(tmp_path)
    s.put("a/b.json", b"first", "application/json")
    s.put_file("a/b.json", io.BytesIO(b"second"), "application/json")
    assert [p.name for p in (tmp_path / "a").iterdir()] == ["b.json"]
    assert s.get("a/b.json") == b"second"


def test_a_failed_write_leaves_nothing_behind(tmp_path):
    class Broken(io.BytesIO):
        def read(self, *args):
            raise OSError("connection reset")

    s = LocalStorage(tmp_path)
    with pytest.raises(OSError):
        s.put_file("a/b.png", Broken(b"scan"), "image/png")
    assert list((tmp_path / "a").iterdir()) == []


def test_list_prefix_skips_writes_in_progress(tmp_path):
    s = LocalStorage(tmp_path)
    s.put("a/b.json", b"{}", "application/json")
    (tmp_path / "a" / ".0123abcd.tmp").write_bytes(b"{")
    assert s.list_prefix("a/") == ["a/b.json"]


def test_gcs_get_of_a_missing_object_raises_key_error():
    exceptions = pytest.importorskip("google.api_core.exceptions")

    class Blob:
        def download_as_bytes(self):
            raise exceptions.NotFound("gone")

    class Bucket:
        def blob(self, key):
            return Blob()

    s = GcsStorage("ac215-test-bucket")
    s.__dict__["_bucket"] = Bucket()
    with pytest.raises(KeyError):
        s.get("no/such/key")


def test_make_storage_defaults_to_local(monkeypatch):
    monkeypatch.delenv("GCS_BUCKET", raising=False)
    s = make_storage()
    assert isinstance(s, LocalStorage)


def test_make_storage_empty_string_is_local(monkeypatch):
    monkeypatch.setenv("GCS_BUCKET", "")
    s = make_storage()
    assert isinstance(s, LocalStorage)


def test_gcs_delete_of_a_missing_object_is_done_as_local():
    exceptions = pytest.importorskip("google.api_core.exceptions")

    class Blob:
        def delete(self):
            raise exceptions.NotFound("gone")

    class Bucket:
        def blob(self, key):
            return Blob()

    s = GcsStorage("ac215-test-bucket")
    s.__dict__["_bucket"] = Bucket()
    s.delete("no/such/key")
