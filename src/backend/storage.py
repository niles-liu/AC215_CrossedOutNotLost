from __future__ import annotations

import functools
import json
import logging
import os
import shutil
import uuid
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, BinaryIO, Protocol

logger = logging.getLogger(__name__)
# GCS's default chunk is 100 MiB, read into memory whole when the size is unknown.
GCS_CHUNK_BYTES = 8 << 20


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def put_file(self, key: str, file: BinaryIO, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def list_prefix(self, prefix: str) -> list[str]: ...
    def put_json(self, key: str, obj: Any) -> None: ...
    def get_json(self, key: str) -> Any: ...


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    # Keys carry ids from request URLs, so ".." or an absolute path must not leave the root.
    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise KeyError(key)
        return path

    # Written to a hidden temporary file and moved into place, so no reader sees a half-written
    # object. On Windows the move fails while another request has the file open: a 503, dev only.
    def _write(self, key: str, write: Callable[[BinaryIO], object]) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{uuid.uuid4().hex}.tmp")
        try:
            with tmp.open("wb") as out:
                write(out)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._write(key, lambda out: out.write(data))

    def put_file(self, key: str, file: BinaryIO, content_type: str) -> None:
        file.seek(0)
        self._write(key, lambda out: shutil.copyfileobj(file, out))

    def get(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise KeyError(key)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def list_prefix(self, prefix: str) -> list[str]:
        try:
            base = self._path(prefix)
        except KeyError:
            return []
        if not base.exists():
            parent = base.parent
            if not parent.is_dir():
                return []
            candidates: Iterable[Path] = parent.rglob("*")
        else:
            candidates = base.rglob("*") if base.is_dir() else [base]
        return sorted(
            p.relative_to(self._root).as_posix()
            for p in candidates
            if p.is_file()
            and not p.name.startswith(".")
            and p.relative_to(self._root).as_posix().startswith(prefix)
        )

    def put_json(self, key: str, obj: Any) -> None:
        self.put(key, json.dumps(obj).encode(), "application/json")

    def get_json(self, key: str) -> Any:
        return json.loads(self.get(key))


class GcsStorage:
    def __init__(self, bucket_name: str) -> None:
        self._bucket_name = bucket_name

    # Connects on first use, not at import, so missing credentials fail that request (503)
    # instead of the app's start.
    @functools.cached_property
    def _bucket(self) -> Any:
        from google.cloud import storage

        return storage.Client().bucket(self._bucket_name)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._bucket.blob(key).upload_from_string(data, content_type=content_type)

    def put_file(self, key: str, file: BinaryIO, content_type: str) -> None:
        blob = self._bucket.blob(key, chunk_size=GCS_CHUNK_BYTES)
        blob.upload_from_file(file, content_type=content_type, rewind=True)

    def get(self, key: str) -> bytes:
        from google.api_core.exceptions import NotFound

        try:
            return self._bucket.blob(key).download_as_bytes()
        except NotFound:
            raise KeyError(key)

    def delete(self, key: str) -> None:
        from google.api_core.exceptions import NotFound

        try:
            self._bucket.blob(key).delete()
        except NotFound:
            pass  # as LocalStorage: deleting what is gone is done

    def list_prefix(self, prefix: str) -> list[str]:
        return sorted(b.name for b in self._bucket.list_blobs(prefix=prefix))

    def put_json(self, key: str, obj: Any) -> None:
        self.put(key, json.dumps(obj).encode(), "application/json")

    def get_json(self, key: str) -> Any:
        return json.loads(self.get(key))


def make_storage() -> Storage:
    bucket = os.environ.get("GCS_BUCKET", "")
    if not bucket:
        root = Path(os.environ.get("UPLOAD_DIR", "_uploads"))
        logger.info("GCS_BUCKET not set; using local storage at %s", root.resolve())
        return LocalStorage(root)
    logger.info("Using GCS storage: gs://%s", bucket)
    return GcsStorage(bucket)
