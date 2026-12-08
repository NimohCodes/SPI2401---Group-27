"""Shared fixtures for notification and concurrency tests."""

import threading

import pytest

from kyucampusgrade.notifications.callbacks import NotificationDispatcher
from kyucampusgrade.server.grading_service import GradingService

VALID_URI = "PYRO:receiver@localhost:9999"


class FakeDelivery:
    """A stand-in for the network call that records what was sent."""

    def __init__(self, fail_for=()):
        self.fail_for = set(fail_for)
        self.sent = []
        self._lock = threading.Lock()

    def __call__(self, callback_uri, payload, timeout):
        if callback_uri in self.fail_for:
            raise ConnectionError("student unreachable")
        with self._lock:
            self.sent.append((callback_uri, payload))


@pytest.fixture
def delivery():
    return FakeDelivery()


@pytest.fixture
def dispatcher(delivery):
    d = NotificationDispatcher(deliver=delivery, attempts=2, retry_delay=0)
    yield d
    d.shutdown()


@pytest.fixture
def notifying_service(dispatcher):
    return GradingService(dispatcher=dispatcher)