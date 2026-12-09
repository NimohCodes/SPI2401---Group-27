"""
Student subscriptions for KYUCampusGrade.

"""

from threading import RLock

import Pyro5.api
import Pyro5.errors


def _require_text(value, description):
    if not value or not isinstance(value, str) or not value.strip():
        raise ValueError(f"A valid {description} is required.")


def _validate_callback_uri(callback_uri):
    _require_text(callback_uri, "callback URI")

    try:
        Pyro5.api.URI(callback_uri)
    except Pyro5.errors.PyroError as error:
        raise ValueError("The callback URI is not a valid Pyro URI.") from error


class SubscriptionRegistry:
    """
    Thread-safe record of which students want to hear about which units.

    Structure: {unit_code: {student_id: callback_uri}}

    A student has at most one subscription per unit, so subscribing twice
    simply replaces the callback URI (for example after the student
    restarts their client and gets a new URI).
    """

    def __init__(self):
        self._subscriptions = {}
        self._lock = RLock()

    def subscribe(self, student_id, unit_code, callback_uri):
        """
        Register a student for a unit.

        Returns True for a new subscription, False if an existing one was
        updated.
        """
        _require_text(student_id, "student ID")
        _require_text(unit_code, "unit code")
        _validate_callback_uri(callback_uri)

        with self._lock:
            unit_subscribers = self._subscriptions.setdefault(unit_code, {})
            is_new = student_id not in unit_subscribers
            unit_subscribers[student_id] = callback_uri

        return is_new

    def unsubscribe(self, student_id, unit_code):
        """Remove a subscription. Returns True if one existed."""
        with self._lock:
            unit_subscribers = self._subscriptions.get(unit_code)

            if not unit_subscribers or student_id not in unit_subscribers:
                return False

            del unit_subscribers[student_id]

            if not unit_subscribers:
                del self._subscriptions[unit_code]

            return True

    def is_subscribed(self, student_id, unit_code):
        with self._lock:
            return student_id in self._subscriptions.get(unit_code, {})

    def count(self, unit_code):
        """Number of students currently subscribed to a unit."""
        with self._lock:
            return len(self._subscriptions.get(unit_code, {}))

    def take_subscribers(self, unit_code):
        """
        Atomically remove and return every subscriber of a unit.

        Results are published once, so each subscription is a one-shot
        request: after the unit is published the subscribers are handed to
        the dispatcher and the registry no longer holds them.

        Returns {student_id: callback_uri}.
        """
        with self._lock:
            return self._subscriptions.pop(unit_code, {})