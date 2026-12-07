
"""
Unit tests for the KYUCampusGrade grading service.
"""

import pytest

from kyucampusgrade.server.grading_service import GradingService


@pytest.fixture
def service():
    """Create a fresh grading service for each test."""
    return GradingService()


def test_submit_mark_successfully(service):
    result = service.submitMark("KYU001", "SPC2401", 78)

    assert result["success"] is True
    assert result["student_id"] == "KYU001"
    assert result["unit_code"] == "SPC2401"
    assert result["mark"] == 78


def test_submit_mark_rejects_invalid_mark(service):
    with pytest.raises(ValueError):
        service.submitMark("KYU001", "SPC2401", 120)


def test_submit_mark_rejects_negative_mark(service):
    with pytest.raises(ValueError):
        service.submitMark("KYU001", "SPC2401", -5)


def test_submit_mark_rejects_non_numeric_mark(service):
    with pytest.raises(ValueError):
        service.submitMark("KYU001", "SPC2401", "seventy")


def test_student_cannot_retrieve_unpublished_mark(service):
    service.submitMark("KYU001", "SPC2401", 78)

    with pytest.raises(ValueError, match="not published"):
        service.getMark("KYU001", "SPC2401")


def test_publish_marks_successfully(service):
    service.submitMark("KYU001", "SPC2401", 78)
    service.submitMark("KYU002", "SPC2401", 85)

    result = service.publishMarks("SPC2401")

    assert result["success"] is True
    assert result["published_count"] == 2


def test_student_can_retrieve_published_mark(service):
    service.submitMark("KYU001", "SPC2401", 78)
    service.publishMarks("SPC2401")

    mark = service.getMark("KYU001", "SPC2401")

    assert mark == 78


def test_unknown_student_cannot_retrieve_mark(service):
    service.submitMark("KYU001", "SPC2401", 78)
    service.publishMarks("SPC2401")

    with pytest.raises(ValueError, match="No mark found"):
        service.getMark("KYU999", "SPC2401")


def test_cannot_publish_unit_without_marks(service):
    with pytest.raises(ValueError, match="no marks"):
        service.publishMarks("SPC2401")


def test_cannot_change_marks_after_publication(service):
    service.submitMark("KYU001", "SPC2401", 78)
    service.publishMarks("SPC2401")

    with pytest.raises(ValueError, match="already been published"):
        service.submitMark("KYU001", "SPC2401", 90)


# reject boolean marks
def test_submit_mark_rejects_boolean_mark(service):
    with pytest.raises(ValueError):
        service.submitMark("KYU001", "SPC2401", True)


# accept zero
def test_submit_mark_accepts_zero(service):
    result = service.submitMark("KYU001", "SPC2401", 0)

    assert result["success"] is True
    assert result["mark"] == 0


# accept 100
def test_submit_mark_accepts_maximum_mark(service):
    result = service.submitMark("KYU001", "SPC2401", 100)

    assert result["success"] is True
    assert result["mark"] == 100