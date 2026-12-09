"""Unit tests for student subscriptions."""

import pytest

from kyucampusgrade.notifications.subscriptions import SubscriptionRegistry

URI = "PYRO:receiver@localhost:9999"


@pytest.fixture
def registry():
    return SubscriptionRegistry()


def test_subscribe_new_student(registry):
    assert registry.subscribe("KYU001", "SPC2401", URI) is True
    assert registry.is_subscribed("KYU001", "SPC2401")
    assert registry.count("SPC2401") == 1


def test_subscribing_again_updates_instead_of_duplicating(registry):
    registry.subscribe("KYU001", "SPC2401", URI)
    new_uri = "PYRO:receiver@localhost:7777"

    assert registry.subscribe("KYU001", "SPC2401", new_uri) is False
    assert registry.count("SPC2401") == 1
    assert registry.take_subscribers("SPC2401") == {"KYU001": new_uri}


@pytest.mark.parametrize("student_id", ["", "  ", None, 42])
def test_rejects_invalid_student_id(registry, student_id):
    with pytest.raises(ValueError, match="student ID"):
        registry.subscribe(student_id, "SPC2401", URI)


@pytest.mark.parametrize("unit_code", ["", "  ", None, 42])
def test_rejects_invalid_unit_code(registry, unit_code):
    with pytest.raises(ValueError, match="unit code"):
        registry.subscribe("KYU001", unit_code, URI)


@pytest.mark.parametrize("uri", ["", None, "not-a-uri", "http://example.com"])
def test_rejects_invalid_callback_uri(registry, uri):
    with pytest.raises(ValueError, match="callback URI"):
        registry.subscribe("KYU001", "SPC2401", uri)


def test_unsubscribe(registry):
    registry.subscribe("KYU001", "SPC2401", URI)

    assert registry.unsubscribe("KYU001", "SPC2401") is True
    assert registry.count("SPC2401") == 0


def test_unsubscribe_unknown_returns_false(registry):
    assert registry.unsubscribe("KYU001", "SPC2401") is False


def test_take_subscribers_removes_them(registry):
    registry.subscribe("KYU001", "SPC2401", URI)
    registry.subscribe("KYU002", "SPC2401", URI)

    taken = registry.take_subscribers("SPC2401")

    assert set(taken) == {"KYU001", "KYU002"}
    assert registry.count("SPC2401") == 0
    assert registry.take_subscribers("SPC2401") == {}


def test_subscriptions_are_per_unit(registry):
    registry.subscribe("KYU001", "SPC2401", URI)
    registry.subscribe("KYU001", "SPC2402", URI)

    registry.take_subscribers("SPC2401")

    assert registry.is_subscribed("KYU001", "SPC2402")