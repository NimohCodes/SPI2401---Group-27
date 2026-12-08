"""
End-to-end notification delivery over real Pyro5 sockets.

"""

import threading

import Pyro5.api
import pytest

from kyucampusgrade.clients.student_notifications import (
    NotificationReceiver,
    start_receiver,
)
from kyucampusgrade.notifications.callbacks import NotificationDispatcher
from kyucampusgrade.server.grading_service import GradingService


@pytest.fixture
def real_service():
    dispatcher = NotificationDispatcher(timeout=2, attempts=1, retry_delay=0)
    yield GradingService(dispatcher=dispatcher)
    dispatcher.shutdown()


@pytest.fixture
def student():
    receiver = NotificationReceiver(on_notification=lambda payload: None)
    daemon, uri = start_receiver(receiver)
    yield receiver, uri
    daemon.shutdown()


def test_student_receives_callback_when_results_published(real_service, student):
    receiver, uri = student
    real_service.submitMark("KYU001", "SPC2401", 78)
    real_service.subscribe("KYU001", "SPC2401", uri)

    real_service.publishMarks("SPC2401")

    assert receiver.arrived.wait(timeout=5)
    assert receiver.received[0]["unit_code"] == "SPC2401"
    assert real_service.getMark("KYU001", "SPC2401") == 78


def test_many_students_receive_callbacks_concurrently(real_service):
    students = []
    for i in range(10):
        receiver = NotificationReceiver(on_notification=lambda payload: None)
        daemon, uri = start_receiver(receiver)
        students.append((receiver, daemon))
        real_service.subscribe(f"KYU{i:03}", "SPC2401", uri)

    real_service.submitMark("KYU000", "SPC2401", 60)
    real_service.publishMarks("SPC2401")

    try:
        assert all(r.arrived.wait(timeout=5) for r, _ in students)
    finally:
        for _, daemon in students:
            daemon.shutdown()


def test_offline_student_gets_pending_notification(real_service):
    receiver = NotificationReceiver(on_notification=lambda payload: None)
    daemon, uri = start_receiver(receiver)
    daemon.shutdown()  # the student's client is now closed

    real_service.submitMark("KYU001", "SPC2401", 78)
    real_service.subscribe("KYU001", "SPC2401", uri)
    real_service.publishMarks("SPC2401")
    real_service._dispatcher.shutdown(wait=True)

    missed = real_service.getPendingNotifications("KYU001")
    assert [m["unit_code"] for m in missed] == ["SPC2401"]


def test_service_is_reachable_by_many_remote_clients_at_once():
    """The configured threaded Pyro server handles parallel remote calls."""
    from kyucampusgrade.concurrency.synchronization import (
        configure_pyro_concurrency,
    )

    configure_pyro_concurrency(16)
    service = GradingService()
    daemon = Pyro5.api.Daemon()
    uri = daemon.register(service)
    threading.Thread(target=daemon.requestLoop, daemon=True).start()

    errors = []

    def client(i):
        try:
            with Pyro5.api.Proxy(uri) as remote:
                remote.submitMark(f"KYU{i:03}", "SPC2401", i)
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=client, args=(i,)) for i in range(30)]
    [t.start() for t in threads]
    [t.join(timeout=10) for t in threads]

    try:
        with Pyro5.api.Proxy(uri) as remote:
            remote.publishMarks("SPC2401")
            assert remote.getMark("KYU029", "SPC2401") == 29
        assert errors == []
    finally:
        daemon.shutdown()