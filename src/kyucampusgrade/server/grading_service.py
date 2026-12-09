"""
Core grading service for KYUCampusGrade.

Stores marks, accepts mark submissions, retrieves published marks,
and publishes results for individual units.
"""

from threading import RLock

import Pyro5.api
from kyucampusgrade.notifications.callbacks import NotificationDispatcher
from kyucampusgrade.notifications.subscriptions import SubscriptionRegistry
from kyucampusgrade.reliability.request_tracking import RequestTracker


@Pyro5.api.expose
class GradingService:
    def __init__(self, subscriptions=None, dispatcher=None):
        # Structure: {unit_code: {student_id: mark}}
        self.marks = {}

        # Units whose results have been published
        self.published_units = set()

        # Protect shared data when multiple requests arrive
        self.lock = RLock()
        self.request_tracker = RequestTracker()
        self._subscriptions = (
            subscriptions if subscriptions is not None else SubscriptionRegistry()
        )
        self._dispatcher = (
            dispatcher if dispatcher is not None else NotificationDispatcher()
        )

    def submitMark(self, studentId, unitCode, mark, requestId=None):
        """Submit or update a student's mark for a unit."""

        if not isinstance(studentId, str) or not studentId.strip():
            raise ValueError("A valid student ID is required.")

        if not isinstance(unitCode, str) or not unitCode.strip():
            raise ValueError("A valid unit code is required.")

        if isinstance(mark, bool) or not isinstance(mark, (int, float)):
            raise ValueError("Mark must be a number.")

        if not 0 <= mark <= 100:
            raise ValueError("Mark must be between 0 and 100.")

        def submit():
            with self.lock:
                if unitCode in self.published_units:
                    raise ValueError(
                        "Marks have already been published for this unit."
                    )

                if unitCode not in self.marks:
                    self.marks[unitCode] = {}

                self.marks[unitCode][studentId] = mark

            return {
                "success": True,
                "message": "Mark submitted successfully.",
                "student_id": studentId,
                "unit_code": unitCode,
                "mark": mark,
            }

        fingerprint = ("submitMark", studentId, unitCode, mark)
        return self.request_tracker.execute(requestId, fingerprint, submit)

    def getMark(self, studentId, unitCode):
        """Retrieve a student's mark if the unit results are published."""

        with self.lock:
            if unitCode not in self.published_units:
                raise ValueError("Results for this unit are not published.")

            if unitCode not in self.marks:
                raise ValueError("No marks found for this unit.")

            if studentId not in self.marks[unitCode]:
                raise ValueError("No mark found for this student.")

            return self.marks[unitCode][studentId]

    def publishMarks(self, unitCode):
        """Publish all submitted marks for a unit."""

        if not unitCode or not isinstance(unitCode, str):
            raise ValueError("A valid unit code is required.")

        with self.lock:
            if unitCode not in self.marks or not self.marks[unitCode]:
                raise ValueError("There are no marks to publish for this unit.")

            first_publication = unitCode not in self.published_units
            self.published_units.add(unitCode)

            number_of_marks = len(self.marks[unitCode])

            # Taken under the same lock that marks the unit as published,
            # so a student subscribing at the same moment is either in this
            # list or is told the results are already out (see subscribe).
            subscribers = (
                self._subscriptions.take_subscribers(unitCode)
                if first_publication
                else {}
            )

        # Deliver outside the lock: callbacks run on worker threads and
        # never hold up other clients.
        self._dispatcher.dispatch(unitCode, subscribers)

        return {
            "success": True,
            "message": f"Results for {unitCode} published successfully.",
            "unit_code": unitCode,
            "published_count": number_of_marks,
            "notifications_queued": len(subscribers),
        }

    def subscribe(self, studentId, unitCode, callbackUri):
        """
        Ask to be notified when a unit's results are published.

        callbackUri is the Pyro5 URI of an object in the student's client
        that has a notify(payload) method.
        """
        with self.lock:
            if unitCode in self.published_units:
                return {
                    "success": True,
                    "already_published": True,
                    "message": "Results for this unit are already published.",
                    "unit_code": unitCode,
                }

            self._subscriptions.subscribe(studentId, unitCode, callbackUri)

        return {
            "success": True,
            "already_published": False,
            "message": f"You will be notified when {unitCode} is published.",
            "unit_code": unitCode,
        }

    def unsubscribe(self, studentId, unitCode):
        """Cancel a notification subscription."""
        removed = self._subscriptions.unsubscribe(studentId, unitCode)

        return {
            "success": True,
            "removed": removed,
            "unit_code": unitCode,
        }

    def getPendingNotifications(self, studentId):
        """
        Collect notifications that could not be delivered while the
        student's client was offline. They are cleared once returned.
        """
        return self._dispatcher.take_pending(studentId)
