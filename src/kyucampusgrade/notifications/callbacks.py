"""
Notification callbacks for KYUCampusGrade.

"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock

import Pyro5.api

from kyucampusgrade.concurrency.synchronization import AtomicCounter


logger = logging.getLogger(__name__)

RESULTS_PUBLISHED = "RESULTS_PUBLISHED"


def build_published_payload(unit_code):
    """
    The message sent to students.

    It deliberately contains no marks: students fetch their own mark with
    getMark(), which keeps results private to each student.
    """
    return {
        "type": RESULTS_PUBLISHED,
        "unit_code": unit_code,
        "message": f"Results for {unit_code} have been published.",
        "published_at": datetime.now(timezone.utc).isoformat(),
    }


def pyro_deliver(callback_uri, payload, timeout):
    """Call ``notify(payload)`` on the student's callback object."""
    with Pyro5.api.Proxy(callback_uri) as receiver:
        receiver._pyroTimeout = timeout
        receiver.notify(payload)


@dataclass(frozen=True)
class DeliveryResult:
    student_id: str
    unit_code: str
    delivered: bool
    attempts: int
    error: str = ""


class NotificationDispatcher:
    """
    Delivers notifications concurrently and tracks the outcome.

    ``deliver`` is a function ``(callback_uri, payload, timeout)`` that
    performs the remote call. It defaults to a real Pyro5 call and can be
    replaced in tests.
    """

    def __init__(
        self,
        deliver=pyro_deliver,
        max_workers=8,
        timeout=3.0,
        attempts=3,
        retry_delay=0.2,
    ):
        if attempts < 1:
            raise ValueError("At least one delivery attempt is required.")

        self._deliver = deliver
        self._timeout = timeout
        self._attempts = attempts
        self._retry_delay = retry_delay
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="notify",
        )

        self._pending = {}  # {student_id: [payload, ...]}
        self._pending_lock = Lock()

        self.delivered_count = AtomicCounter()
        self.failed_count = AtomicCounter()

    def dispatch(self, unit_code, subscribers):
        """
        Notify subscribers that a unit has been published.

        ``subscribers`` is {student_id: callback_uri}. Returns immediately
        with one Future per subscriber; each resolves to a DeliveryResult.
        """
        payload = build_published_payload(unit_code)

        return [
            self._executor.submit(
                self._deliver_one, student_id, unit_code, callback_uri, payload
            )
            for student_id, callback_uri in subscribers.items()
        ]

    def _deliver_one(self, student_id, unit_code, callback_uri, payload):
        last_error = ""

        for attempt in range(1, self._attempts + 1):
            try:
                self._deliver(callback_uri, payload, self._timeout)
            except Exception as error:  # a bad client must never crash us
                last_error = f"{type(error).__name__}: {error}"
                logger.warning(
                    "Notification to %s for %s failed (attempt %d/%d): %s",
                    student_id, unit_code, attempt, self._attempts, last_error,
                )
                if attempt < self._attempts:
                    time.sleep(self._retry_delay)
            else:
                self.delivered_count.increment()
                return DeliveryResult(student_id, unit_code, True, attempt)

        self._store_pending(student_id, payload)
        self.failed_count.increment()
        return DeliveryResult(
            student_id, unit_code, False, self._attempts, last_error
        )

    def _store_pending(self, student_id, payload):
        with self._pending_lock:
            self._pending.setdefault(student_id, []).append(payload)

    def take_pending(self, student_id):
        """Return and clear the notifications a student missed."""
        with self._pending_lock:
            return self._pending.pop(student_id, [])

    def shutdown(self, wait=True):
        self._executor.shutdown(wait=wait)