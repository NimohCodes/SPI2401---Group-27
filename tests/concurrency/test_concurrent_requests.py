"""Many clients using the grading service at the same time."""

import threading
from concurrent.futures import ThreadPoolExecutor

from kyucampusgrade.concurrency.synchronization import AtomicCounter
from kyucampusgrade.server.grading_service import GradingService
from tests.conftest import VALID_URI

CLIENTS = 50


def run_together(tasks):
    """Start every task at the same instant and wait for all of them."""
    barrier = threading.Barrier(len(tasks))

    def wrapped(task):
        barrier.wait()
        return task()

    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        return [f.result() for f in [pool.submit(wrapped, t) for t in tasks]]


def test_atomic_counter_loses_no_increments():
    counter = AtomicCounter()

    run_together([lambda: [counter.increment() for _ in range(1000)]] * CLIENTS)

    assert counter.value == CLIENTS * 1000


def test_concurrent_submissions_are_all_stored(notifying_service):
    run_together(
        [
            lambda i=i: notifying_service.submitMark(f"KYU{i:03}", "SPC2401", i)
            for i in range(CLIENTS)
        ]
    )
    notifying_service.publishMarks("SPC2401")

    for i in range(CLIENTS):
        assert notifying_service.getMark(f"KYU{i:03}", "SPC2401") == i


def test_concurrent_subscriptions_are_all_recorded(
    notifying_service, dispatcher, delivery
):
    notifying_service.submitMark("KYU000", "SPC2401", 50)

    run_together(
        [
            lambda i=i: notifying_service.subscribe(
                f"KYU{i:03}", "SPC2401", VALID_URI
            )
            for i in range(CLIENTS)
        ]
    )
    result = notifying_service.publishMarks("SPC2401")
    dispatcher.shutdown(wait=True)

    assert result["notifications_queued"] == CLIENTS
    assert len(delivery.sent) == CLIENTS


def test_publishing_from_many_threads_notifies_each_student_once(
    notifying_service, dispatcher, delivery
):
    notifying_service.submitMark("KYU000", "SPC2401", 50)
    for i in range(CLIENTS):
        notifying_service.subscribe(f"KYU{i:03}", "SPC2401", VALID_URI)

    run_together([lambda: notifying_service.publishMarks("SPC2401")] * 20)
    dispatcher.shutdown(wait=True)

    assert len(delivery.sent) == CLIENTS


def test_students_reading_while_lecturer_publishes(notifying_service):
    for i in range(CLIENTS):
        notifying_service.submitMark(f"KYU{i:03}", "SPC2401", i)

    def read(i):
        try:
            return notifying_service.getMark(f"KYU{i:03}", "SPC2401")
        except ValueError:  # read before publication: allowed, not a crash
            return None

    tasks = [lambda i=i: read(i) for i in range(CLIENTS)]
    tasks.append(lambda: notifying_service.publishMarks("SPC2401"))

    outcomes = run_together(tasks)

    for i, value in enumerate(outcomes[:CLIENTS]):
        assert value in (None, i)


def test_no_student_is_lost_when_subscribing_races_with_publishing():
    """
    A student who subscribes while the lecturer publishes must either be
    notified or be told the results are already published. Never neither,
    and never both.

    The registry is slowed down so that publishing is attempted while the
    subscription is half-way through. This forces the unlucky ordering
    every time instead of hoping the scheduler produces it.
    """
    from kyucampusgrade.notifications.callbacks import NotificationDispatcher
    from kyucampusgrade.notifications.subscriptions import SubscriptionRegistry
    from tests.conftest import FakeDelivery

    class SlowRegistry(SubscriptionRegistry):
        def __init__(self):
            super().__init__()
            self.inside_subscribe = threading.Event()
            self.continue_subscribe = threading.Event()

        def subscribe(self, student_id, unit_code, callback_uri):
            self.inside_subscribe.set()
            self.continue_subscribe.wait(timeout=5)
            return super().subscribe(student_id, unit_code, callback_uri)

    delivery = FakeDelivery()
    dispatcher = NotificationDispatcher(deliver=delivery, retry_delay=0)
    registry = SlowRegistry()
    service = GradingService(subscriptions=registry, dispatcher=dispatcher)
    service.submitMark("KYU000", "SPC2401", 50)

    outcome = {}
    subscriber = threading.Thread(
        target=lambda: outcome.update(
            subscribe=service.subscribe("KYU001", "SPC2401", VALID_URI)
        )
    )
    publisher = threading.Thread(
        target=lambda: service.publishMarks("SPC2401")
    )

    subscriber.start()
    assert registry.inside_subscribe.wait(timeout=5)
    publisher.start()
    publisher.join(timeout=0.2)  # publish gets every chance to slip past
    registry.continue_subscribe.set()
    subscriber.join(timeout=5)
    publisher.join(timeout=5)
    dispatcher.shutdown(wait=True)

    told_already_published = outcome["subscribe"]["already_published"]
    was_notified = len(delivery.sent) == 1

    assert told_already_published != was_notified