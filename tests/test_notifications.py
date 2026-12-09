"""Unit tests for notification delivery, failures and pending messages."""

from concurrent.futures import wait

import pytest

from kyucampusgrade.notifications.callbacks import (
    RESULTS_PUBLISHED,
    NotificationDispatcher,
)
from tests.conftest import VALID_URI, FakeDelivery

OTHER_URI = "PYRO:receiver@localhost:8888"


def results(futures):
    done, _ = wait(futures, timeout=5)
    assert len(done) == len(futures)
    return [f.result() for f in futures]


def test_dispatch_delivers_to_every_subscriber(dispatcher, delivery):
    futures = dispatcher.dispatch(
        "SPC2401", {"KYU001": VALID_URI, "KYU002": OTHER_URI}
    )

    assert all(r.delivered for r in results(futures))
    assert {uri for uri, _ in delivery.sent} == {VALID_URI, OTHER_URI}
    assert dispatcher.delivered_count.value == 2
    assert dispatcher.failed_count.value == 0


def test_payload_describes_publication_without_marks(dispatcher, delivery):
    results(dispatcher.dispatch("SPC2401", {"KYU001": VALID_URI}))

    _, payload = delivery.sent[0]
    assert payload["type"] == RESULTS_PUBLISHED
    assert payload["unit_code"] == "SPC2401"
    assert "published_at" in payload
    assert "mark" not in payload


def test_dispatch_with_no_subscribers_is_a_no_op(dispatcher):
    assert dispatcher.dispatch("SPC2401", {}) == []


def test_failed_delivery_is_kept_as_pending():
    delivery = FakeDelivery(fail_for={VALID_URI})
    dispatcher = NotificationDispatcher(
        deliver=delivery, attempts=2, retry_delay=0
    )

    (result,) = results(dispatcher.dispatch("SPC2401", {"KYU001": VALID_URI}))

    assert result.delivered is False
    assert result.attempts == 2
    assert "ConnectionError" in result.error
    assert dispatcher.failed_count.value == 1

    pending = dispatcher.take_pending("KYU001")
    assert len(pending) == 1
    assert pending[0]["unit_code"] == "SPC2401"
    dispatcher.shutdown()


def test_pending_notifications_are_cleared_once_collected():
    dispatcher = NotificationDispatcher(
        deliver=FakeDelivery(fail_for={VALID_URI}), attempts=1, retry_delay=0
    )
    results(dispatcher.dispatch("SPC2401", {"KYU001": VALID_URI}))

    assert len(dispatcher.take_pending("KYU001")) == 1
    assert dispatcher.take_pending("KYU001") == []
    dispatcher.shutdown()


def test_one_unreachable_student_does_not_block_others():
    delivery = FakeDelivery(fail_for={VALID_URI})
    dispatcher = NotificationDispatcher(
        deliver=delivery, attempts=1, retry_delay=0
    )

    outcome = results(
        dispatcher.dispatch(
            "SPC2401", {"KYU001": VALID_URI, "KYU002": OTHER_URI}
        )
    )

    delivered = {r.student_id: r.delivered for r in outcome}
    assert delivered == {"KYU001": False, "KYU002": True}
    dispatcher.shutdown()


def test_delivery_retries_before_giving_up():
    calls = []

    def flaky(uri, payload, timeout):
        calls.append(uri)
        if len(calls) < 3:
            raise TimeoutError("slow network")

    dispatcher = NotificationDispatcher(
        deliver=flaky, attempts=3, retry_delay=0
    )

    (result,) = results(dispatcher.dispatch("SPC2401", {"KYU001": VALID_URI}))

    assert result.delivered is True
    assert result.attempts == 3
    assert dispatcher.take_pending("KYU001") == []
    dispatcher.shutdown()


def test_requires_at_least_one_attempt():
    with pytest.raises(ValueError):
        NotificationDispatcher(attempts=0)