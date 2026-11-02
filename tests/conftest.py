import pytest

from src.backend.storage import LocalStorage


@pytest.fixture
def local_store(tmp_path, monkeypatch):
    # Imported here so suites that never load the app run without the deploy group's FastAPI.
    import src.backend.app as backend

    s = LocalStorage(tmp_path)
    monkeypatch.setattr(backend, "store", s)
    return s
