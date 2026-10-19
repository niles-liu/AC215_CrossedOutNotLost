from __future__ import annotations

import functools
import json
import logging
import os
import shutil
from collections.abc import Iterable
from pathlib import Path
from typing import Any, BinaryIO, Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@runtime_checkable
class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def put_file(self, key: str, file: BinaryIO, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def list_prefix(self, prefix: str) -> list[str]: ...
    def put_json(self, key: str, obj: Any) -> None: ...
    def get_json(self, key: str) -> Any: ...


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    # Keys will carry ids from request URLs: one with ".." or an absolute path must not reach
    # outside the root.
    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise KeyError(key)
        return path

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def put_file(self, key: str, file: BinaryIO, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        file.seek(0)
        with path.open("wb") as out:
            shutil.copyfileobj(file, out)

    def get(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise KeyError(key)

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
            if p.is_file() and p.relative_to(self._root).as_posix().startswith(prefix)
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
        self._bucket.blob(key).upload_from_file(file, content_type=content_type, rewind=True)

    def get(self, key: str) -> bytes:
        blob = self._bucket.blob(key)
        if not blob.exists():
            raise KeyError(key)
        return blob.download_as_bytes()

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
