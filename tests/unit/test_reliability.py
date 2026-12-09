"""Reliability checks owned by the Wayne reliability and testing task."""

from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import pytest

from kyucampusgrade.server.grading_service import GradingService


def test_identical_request_id_does_not_apply_request_twice():
    service = GradingService()

    first = service.submitMark("KYU001", "SPC2401", 78, requestId="req-1")
    second = service.submitMark("KYU001", "SPC2401", 78, requestId="req-1")

    assert first == second
    assert service.marks == {"SPC2401": {"KYU001": 78}}


def test_request_id_cannot_be_reused_for_different_data():
    service = GradingService()
    service.submitMark("KYU001", "SPC2401", 78, requestId="req-1")

    with pytest.raises(ValueError, match="already used"):
        service.submitMark("KYU002", "SPC2401", 85, requestId="req-1")


@pytest.mark.parametrize("request_id", ["", "   ", 42])
def test_request_id_must_be_non_empty_text(request_id):
    with pytest.raises(ValueError, match="Request ID"):
        GradingService().submitMark("KYU001", "SPC2401", 78, requestId=request_id)


@pytest.mark.parametrize("mark", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_marks_are_rejected(mark):
    with pytest.raises(ValueError, match="between 0 and 100"):
        GradingService().submitMark("KYU001", "SPC2401", mark)


def test_concurrent_requests_keep_every_students_mark():
    service = GradingService()
    submissions = [(f"KYU{i:03}", "SPC2401", i % 101) for i in range(100)]

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda args: service.submitMark(*args), submissions))

    assert len(results) == 100
    assert len(service.marks["SPC2401"]) == 100
    assert all(service.marks["SPC2401"][student] == mark for student, _, mark in submissions)


def test_repeated_concurrent_request_id_executes_once():
    service = GradingService()

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(
            lambda _: service.submitMark("KYU001", "SPC2401", 78, requestId="same-id"),
            range(24),
        ))

    assert all(result == results[0] for result in results)
    assert service.marks == {"SPC2401": {"KYU001": 78}}


def test_basic_response_time_measurement():
    """Record elapsed time for a repeatable in-process request sample."""
    service = GradingService()
    started = perf_counter()
    for index in range(1000):
        service.submitMark(f"KYU{index:04}", "SPC2401", index % 101)
    elapsed = perf_counter() - started

    assert elapsed > 0
    assert len(service.marks["SPC2401"]) == 1000
    print(f"1000 in-process submissions: {elapsed:.6f}s total, "
          f"{elapsed / 1000 * 1000:.3f}ms/request")
