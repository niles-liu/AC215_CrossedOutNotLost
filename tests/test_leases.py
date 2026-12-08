"""Batch leases: replicas sharing one bucket run each batch once, and take over a batch whose
holder has gone quiet."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

import src.backend.app as backend
from src.backend import leases as lease_rules
from src.backend.leases import Leases
from src.backend.storage import GcsStorage, LocalStorage
from tests.test_batches import drain, fake_detector, record, upload

client = TestClient(backend.app)


def test_put_if_writes_only_at_the_version_read(tmp_path):
    s = LocalStorage(tmp_path)
    first = s.put_if("k.json", b"one", "application/json", 0)
    assert first
    assert s.put_if("k.json", b"again", "application/json", 0) is None
    assert s.get_versioned("k.json") == (b"one", first)
    second = s.put_if("k.json", b"two", "application/json", first)
    assert second and second != first
    assert s.put_if("k.json", b"stale", "application/json", first) is None
    assert s.get("k.json") == b"two"


def test_get_versioned_of_a_missing_key_raises_key_error(tmp_path):
    with pytest.raises(KeyError):
        LocalStorage(tmp_path).get_versioned("no.json")


def test_gcs_put_if_is_a_precondition_on_the_generation():
    exceptions = pytest.importorskip("google.api_core.exceptions")

    class Bucket:
        def __init__(self):
            self.data, self.generations, self.writes = {}, {}, 0

        def blob(self, key):
            return Blob(self, key)

        def get_blob(self, key):
            return Blob(self, key) if key in self.generations else None

    class Blob:
        def __init__(self, bucket, key):
            self.bucket, self.key = bucket, key
            self.generation = bucket.generations.get(key)

        def upload_from_string(self, data, content_type, if_generation_match):
            if self.bucket.generations.get(self.key, 0) != if_generation_match:
                raise exceptions.PreconditionFailed("changed")
            self.bucket.writes += 1
            self.bucket.data[self.key] = data
            self.bucket.generations[self.key] = self.generation = self.bucket.writes

        def download_as_bytes(self, if_generation_match):
            assert self.bucket.generations[self.key] == if_generation_match
            return self.bucket.data[self.key]

    s = GcsStorage("ac215-test-bucket")
    s.__dict__["_bucket"] = Bucket()
    with pytest.raises(KeyError):
        s.get_versioned("k")
    first = s.put_if("k", b"one", "application/json", 0)
    assert s.put_if("k", b"two", "application/json", 0) is None
    assert s.get_versioned("k") == (b"one", first)
    assert s.put_if("k", b"two", "application/json", first) == first + 1


def test_a_held_batch_cannot_be_claimed_by_another_instance(tmp_path):
    s = LocalStorage(tmp_path)
    a, b = Leases(lambda: s), Leases(lambda: s)
    assert a.claim("x") and a.holds("x")
    assert not b.claim("x")
    assert b.holder("x") == a.owner


def test_of_two_claims_at_once_one_wins(tmp_path):
    s = LocalStorage(tmp_path)
    a, b = Leases(lambda: s), Leases(lambda: s)
    assert a.claim("x")
    # b read the lease before a's write landed, so it thinks the batch is free.
    b._read = lambda batch_id: (None, 0)  # type: ignore[method-assign]
    assert not b.claim("x")
    assert not b.holds("x")


def test_a_lease_that_ran_out_is_taken_over_and_its_old_holder_lets_go(tmp_path):
    s = LocalStorage(tmp_path)
    quiet, other = Leases(lambda: s, ttl=-1), Leases(lambda: s)
    assert quiet.claim("x")
    assert other.holder("x") is None
    assert other.claim("x")
    quiet.renew()
    assert not quiet.holds("x")
    assert other.holder("x") == other.owner


def test_renewing_keeps_the_lease(tmp_path):
    s = LocalStorage(tmp_path)
    a, b = Leases(lambda: s), Leases(lambda: s)
    assert a.claim("x")
    a.renew()
    a.renew()
    assert a.holds("x") and not b.claim("x")


def test_a_holder_stops_before_its_lease_runs_out_even_if_renewals_fail(tmp_path):
    s = LocalStorage(tmp_path)
    a, b = Leases(lambda: s, ttl=lease_rules.MARGIN_S + 0.2), Leases(lambda: s)
    assert a.claim("x") and a.holds("x")
    time.sleep(0.3)
    assert not a.holds("x")
    assert not b.claim("x")  # the lease itself has not run out: no one works on the batch


def test_a_write_whose_answer_was_lost_still_counts(tmp_path):
    class LostAnswer(LocalStorage):
        def put_if(self, key, data, content_type, version):
            super().put_if(key, data, content_type, version)
            return None  # as when GCS's retry of a write that landed is refused as stale

    s = LostAnswer(tmp_path)
    a, b = Leases(lambda: s), Leases(lambda: s)
    assert a.claim("x")
    a.renew()
    assert a.holds("x") and not b.claim("x")


def test_a_released_batch_can_be_taken_at_once(tmp_path):
    s = LocalStorage(tmp_path)
    a, b = Leases(lambda: s), Leases(lambda: s)
    assert a.claim("x") and a.claim("y")
    a.release("x")
    assert not a.holds("x") and b.holder("x") is None
    assert b.claim("x")
    a.release_all()
    assert b.claim("y")


def test_a_storage_error_claims_nothing(tmp_path):
    class Down(LocalStorage):
        def get_versioned(self, key):
            raise OSError("unavailable")

    a = Leases(lambda: Down(tmp_path))
    assert not a.claim("x") and not a.holds("x")


def held_by_another(store, batch_id: str, until: float | None = None) -> None:
    lease = {"owner": "other-pod", "until": time.time() + 60 if until is None else until}
    store.put_json(Leases.key(batch_id), lease)


def left_processing(store, batch_id: str) -> None:
    saved = record(store, batch_id)
    saved["batch"]["status"] = "processing"
    store.put_json(f"uploads/{batch_id}/batch.json", saved)


@pytest.fixture
def calls(monkeypatch):
    seen: list[str] = []

    def counted(ext, data, mode="detect"):
        seen.append(ext)
        return fake_detector(ext, data, mode)

    monkeypatch.setattr(backend, "_answer_in_child", counted)
    return seen


def test_a_batch_another_instance_holds_runs_only_once_its_lease_runs_out(local_store, calls):
    batch = upload(("a.png", b"scan"))
    calls.clear()
    left_processing(local_store, batch["id"])
    held_by_another(local_store, batch["id"])
    backend._resume_batches()
    backend._enqueue(batch["id"])  # queued here before the other instance claimed it
    drain()
    assert calls == []
    assert record(local_store, batch["id"])["batch"]["status"] == "processing"

    held_by_another(local_store, batch["id"], until=time.time() - 1)
    backend._resume_batches()
    drain()
    assert calls == [".png"]
    assert record(local_store, batch["id"])["batch"]["status"] == "ready"
    assert backend.leases.holder(batch["id"]) is None


def test_a_batch_finished_elsewhere_while_queued_is_not_run_again(local_store, calls):
    batch = upload(("a.png", b"scan"))
    calls.clear()
    backend._enqueue(batch["id"])
    drain()
    assert calls == []


def test_a_batch_queued_twice_on_one_instance_runs_once(local_store, monkeypatch):
    seen: list[str] = []
    started, release = threading.Event(), threading.Event()

    def held(ext, data, mode="detect"):
        seen.append(ext)
        started.set()
        release.wait(10)
        return fake_detector(ext, data, mode)

    monkeypatch.setattr(backend, "_answer_in_child", held)
    r = client.post("/api/upload", files=[("files", ("a.png", b"scan", "image/png"))])
    assert started.wait(10)
    backend._resume_batches()  # the sweep finds it processing, and held here
    backend._enqueue(r.json()["id"])
    release.set()
    drain()
    assert seen == [".png"]
    assert record(local_store, r.json()["id"])["batch"]["status"] == "ready"


def test_an_instance_that_loses_its_lease_mid_batch_stops_without_saving(local_store, monkeypatch):
    started, release = threading.Event(), threading.Event()

    def held(ext, data, mode="detect"):
        started.set()
        release.wait(10)
        return fake_detector(ext, data, mode)

    monkeypatch.setattr(backend, "_answer_in_child", held)
    r = client.post("/api/upload", files=[("files", ("a.png", b"scan", "image/png"))])
    batch_id = r.json()["id"]
    assert started.wait(10)
    # This instance went quiet long enough for another to take the batch over.
    held_by_another(local_store, batch_id)
    backend.leases.renew()
    release.set()
    drain()
    assert record(local_store, batch_id)["batch"]["status"] == "processing"
    assert local_store.list_prefix(f"uploads/{batch_id}/items.json") == []
    assert local_store.list_prefix(f"uploads/{batch_id}/pages/") == []
    assert backend.leases.holder(batch_id) == "other-pod"


def test_startup_resumes_and_shutdown_gives_running_batches_up(local_store, monkeypatch):
    batch = upload(("a.png", b"scan"))
    left_processing(local_store, batch["id"])
    started, release = threading.Event(), threading.Event()

    def held(ext, data, mode="detect"):
        started.set()
        release.wait(10)
        return fake_detector(ext, data, mode)

    monkeypatch.setattr(backend, "_answer_in_child", held)
    monkeypatch.setattr(backend, "RENEW_S", 0.05)
    monkeypatch.setattr(backend, "SWEEP_S", 0.05)
    try:
        with TestClient(backend.app):
            assert started.wait(10)
            assert backend.leases.holds(batch["id"])
            time.sleep(0.2)  # the sweep renews the lease and leaves the held batch alone
            assert backend.leases.holder(batch["id"]) == backend.leases.owner
        assert backend.leases.holder(batch["id"]) is None
        release.set()
        drain()
        assert record(local_store, batch["id"])["batch"]["status"] == "processing"
    finally:
        release.set()
        backend._stopping.clear()
