"""Which instance runs a batch. Every replica works from one bucket, so a batch is run only by the
instance holding its lease, `uploads/<batch id>/lease.json`, which it renews while it works. A
lease not renewed for TTL_S has run out, and any instance may then take the batch over; its holder
stops MARGIN_S before that, so the two never work on it at once."""

import json
import logging
import socket
import threading
import time
import uuid
from collections.abc import Callable

from src.backend.storage import Storage

logger = logging.getLogger(__name__)
TTL_S = 60.0
MARGIN_S = 15.0  # far more than clocks on two nodes differ by


class Leases:
    def __init__(self, store: Callable[[], Storage], ttl: float = TTL_S) -> None:
        # The host name is the pod's, so the logs say which replica ran a batch.
        self.owner = f"{socket.gethostname()}-{uuid.uuid4().hex[:6]}"
        self._store, self._ttl = store, ttl
        self._held: dict[str, tuple[int, float]] = {}  # batch id -> (version, until) last written
        self._lock = threading.Lock()

    @staticmethod
    def key(batch_id: str) -> str:
        return f"uploads/{batch_id}/lease.json"

    def _read(self, batch_id: str) -> tuple[dict | None, int]:
        try:
            data, version = self._store().get_versioned(self.key(batch_id))
        except KeyError:
            return None, 0
        return json.loads(data), version

    def _write(self, batch_id: str, version: int, until: float) -> int | None:
        lease = {"owner": self.owner, "until": until}
        new = self._store().put_if(
            self.key(batch_id), json.dumps(lease).encode(), "application/json", version
        )
        if new is None:
            # A write that landed but whose answer was lost is retried, and the retry is refused
            # as stale: the lease then already holds this very write.
            current, current_version = self._read(batch_id)
            if current == lease:
                return current_version
        return new

    def holder(self, batch_id: str) -> str | None:
        """The instance holding the batch, or None when its lease is missing or has run out."""
        lease, _ = self._read(batch_id)
        return lease["owner"] if lease and lease["until"] > time.time() else None

    def claim(self, batch_id: str) -> bool:
        """Takes the batch unless another instance holds it. Of two claiming at once, one wins."""
        with self._lock:
            try:
                lease, version = self._read(batch_id)
                if lease and lease["owner"] != self.owner and lease["until"] > time.time():
                    return False
                until = time.time() + self._ttl
                new = self._write(batch_id, version, until)
            except Exception:
                logger.warning("Claiming batch %s failed", batch_id, exc_info=True)
                return False
            if new is None:
                return False
            self._held[batch_id] = (new, until)
        previous = lease["owner"] if lease and lease["owner"] != self.owner else None
        logger.info(
            "Batch claimed",
            extra={"batch_id": batch_id, "owner": self.owner, "taken_over_from": previous},
        )
        return True

    def holds(self, batch_id: str) -> bool:
        """Whether this instance may still work on the batch: it holds the lease, and the lease
        is not within MARGIN_S of running out, whether or not its renewals have got through."""
        with self._lock:
            held = self._held.get(batch_id)
        return held is not None and time.time() < held[1] - MARGIN_S

    def renew(self) -> None:
        """Pushes back each held lease's end. One another instance has taken since is let go."""
        with self._lock:
            for batch_id, (version, until) in list(self._held.items()):
                try:
                    until = time.time() + self._ttl
                    new = self._write(batch_id, version, until)
                except Exception:
                    logger.warning("Renewing the lease on %s failed", batch_id, exc_info=True)
                    continue
                if new is None:
                    logger.warning("Lost the lease on batch %s", batch_id)
                    del self._held[batch_id]
                else:
                    self._held[batch_id] = (new, until)

    def release(self, batch_id: str) -> None:
        """Ends the lease at once, so another instance can take the batch without waiting."""
        with self._lock:
            held = self._held.pop(batch_id, None)
            if held is None:
                return
            try:
                self._write(batch_id, held[0], 0.0)
            except Exception:
                logger.warning("Releasing batch %s failed", batch_id, exc_info=True)

    def release_all(self) -> None:
        with self._lock:
            held = list(self._held)
        for batch_id in held:
            self.release(batch_id)
