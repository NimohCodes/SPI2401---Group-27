"""
Concurrency helpers for KYUCampusGrade.

"""

from threading import Lock

import Pyro5.api


DEFAULT_THREAD_POOL_SIZE = 40


def configure_pyro_concurrency(thread_pool_size=DEFAULT_THREAD_POOL_SIZE):
    """
    Configure Pyro5 to handle multiple client requests concurrently.

    Must be called before the Pyro daemon is created. The threaded server
    gives every connected client its own worker thread, up to
    ``thread_pool_size`` clients at once.
    """
    if not isinstance(thread_pool_size, int) or thread_pool_size < 1:
        raise ValueError("Thread pool size must be a positive integer.")

    Pyro5.api.config.SERVERTYPE = "thread"
    Pyro5.api.config.THREADPOOL_SIZE = thread_pool_size


class AtomicCounter:
    """A counter that can be incremented safely from many threads."""

    def __init__(self, value=0):
        self._value = value
        self._lock = Lock()

    def increment(self, amount=1):
        with self._lock:
            self._value += amount
            return self._value

    @property
    def value(self):
        with self._lock:
            return self._value