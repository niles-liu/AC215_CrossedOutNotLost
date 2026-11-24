import pytest

from src.backend.storage import LocalStorage


@pytest.fixture
def local_store(tmp_path, monkeypatch):
    # Imported here so suites that never load the app run without the deploy group's FastAPI.
    import src.backend.app as backend

    s = LocalStorage(tmp_path)
    monkeypatch.setattr(backend, "store", s)
    yield s
    # An upload's batch is still being detected in the background; it must not outlive its store.
    backend._batches.submit(lambda: None).result()


@pytest.fixture
def fake(monkeypatch):
    """Detection answered from a canned result (tests/test_batches.py), with no child process."""
    import src.backend.app as backend
    from tests.test_batches import fake_detector

    monkeypatch.setattr(backend, "_answer_in_child", fake_detector)
