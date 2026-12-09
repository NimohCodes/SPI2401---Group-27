"""GradingService behaviour for subscriptions and publish notifications."""

import pytest

from kyucampusgrade.notifications.callbacks import NotificationDispatcher
from kyucampusgrade.server.grading_service import GradingService
from tests.conftest import VALID_URI, FakeDelivery

OTHER_URI = "PYRO:receiver@localhost:8888"


def flush(dispatcher):
    """Wait for queued deliveries to finish."""
    dispatcher.shutdown(wait=True)


def test_subscribed_student_is_notified_on_publish(
    notifying_service, dispatcher, delivery
):
    notifying_service.submitMark("KYU001", "SPC2401", 78)
    notifying_service.subscribe("KYU001", "SPC2401", VALID_URI)

    result = notifying_service.publishMarks("SPC2401")
    flush(dispatcher)

    assert result["notifications_queued"] == 1
    assert [uri for uri, _ in delivery.sent] == [VALID_URI]


def test_only_subscribers_of_that_unit_are_notified(
    notifying_service, dispatcher, delivery
):
    notifying_service.submitMark("KYU001", "SPC2401", 78)
    notifying_service.subscribe("KYU001", "SPC2401", VALID_URI)
    notifying_service.subscribe("KYU002", "SPC2402", OTHER_URI)

    notifying_service.publishMarks("SPC2401")
    flush(dispatcher)

    assert [uri for uri, _ in delivery.sent] == [VALID_URI]


def test_publishing_without_subscribers_still_works(notifying_service):
    notifying_service.submitMark("KYU001", "SPC2401", 78)

    result = notifying_service.publishMarks("SPC2401")

    assert result["success"] is True
    assert result["notifications_queued"] == 0


def test_republishing_does_not_notify_twice(
    notifying_service, dispatcher, delivery
):
    notifying_service.submitMark("KYU001", "SPC2401", 78)
    notifying_service.subscribe("KYU001", "SPC2401", VALID_URI)

    notifying_service.publishMarks("SPC2401")
    second = notifying_service.publishMarks("SPC2401")
    flush(dispatcher)

    assert second["notifications_queued"] == 0
    assert len(delivery.sent) == 1


def test_subscribing_after_publication_reports_already_published(
    notifying_service,
):
    notifying_service.submitMark("KYU001", "SPC2401", 78)
    notifying_service.publishMarks("SPC2401")

    result = notifying_service.subscribe("KYU001", "SPC2401", VALID_URI)

    assert result["already_published"] is True


def test_unsubscribed_student_is_not_notified(
    notifying_service, dispatcher, delivery
):
    notifying_service.submitMark("KYU001", "SPC2401", 78)
    notifying_service.subscribe("KYU001", "SPC2401", VALID_URI)

    result = notifying_service.unsubscribe("KYU001", "SPC2401")
    notifying_service.publishMarks("SPC2401")
    flush(dispatcher)

    assert result["removed"] is True
    assert delivery.sent == []


def test_subscribe_rejects_invalid_input(notifying_service):
    with pytest.raises(ValueError):
        notifying_service.subscribe("KYU001", "SPC2401", "not-a-uri")


def test_offline_student_collects_missed_notification():
    dispatcher = NotificationDispatcher(
        deliver=FakeDelivery(fail_for={VALID_URI}), attempts=1, retry_delay=0
    )
    service = GradingService(dispatcher=dispatcher)
    service.submitMark("KYU001", "SPC2401", 78)
    service.subscribe("KYU001", "SPC2401", VALID_URI)

    service.publishMarks("SPC2401")
    flush(dispatcher)

    missed = service.getPendingNotifications("KYU001")
    assert [m["unit_code"] for m in missed] == ["SPC2401"]
    assert service.getPendingNotifications("KYU001") == []


def test_failed_delivery_does_not_break_publishing():
    dispatcher = NotificationDispatcher(
        deliver=FakeDelivery(fail_for={VALID_URI}), attempts=1, retry_delay=0
    )
    service = GradingService(dispatcher=dispatcher)
    service.submitMark("KYU001", "SPC2401", 78)
    service.subscribe("KYU001", "SPC2401", VALID_URI)

    result = service.publishMarks("SPC2401")
    flush(dispatcher)

    assert result["success"] is True
    assert service.getMark("KYU001", "SPC2401") == 78