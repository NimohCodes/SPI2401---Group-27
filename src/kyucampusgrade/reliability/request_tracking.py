"""In-memory protection against repeated client requests."""

from threading import RLock


class RequestTracker:
    """Cache results by request ID and reject IDs reused for other requests."""

    def __init__(self):
        self._requests = {}
        self._lock = RLock()

    def execute(self, request_id, fingerprint, operation):
        """Run an operation once for an ID and return its cached result later."""
        if request_id is None:
            return operation()
        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("Request ID must be a non-empty string.")

        with self._lock:
            previous = self._requests.get(request_id)
            if previous is not None:
                old_fingerprint, result = previous
                if old_fingerprint != fingerprint:
                    raise ValueError("Request ID was already used for another request.")
                return result.copy()

            result = operation()
            self._requests[request_id] = (fingerprint, result.copy())
            return result
