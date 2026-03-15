"""
Fixed Window algorithm for rate limiting.

Divides time into discrete, non-overlapping windows of fixed length and
enforces a maximum request count per window. Simple and memory-efficient
but susceptible to boundary bursts.
"""

import time
import threading
import math


class FixedWindow:
    """
    A fixed window rate limiter.

    Time is divided into consecutive windows of ``window_seconds`` each.
    A counter tracks the number of requests in the current window. When the
    window expires the counter resets automatically.

    Args:
        max_requests: Maximum requests allowed per window.
        window_seconds: Duration of each window in seconds.
    """

    def __init__(self, max_requests: int, window_seconds: float) -> None:
        if max_requests <= 0:
            raise ValueError("max_requests must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")

        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._count = 0
        self._window_index = self._current_window_index()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def increment(self) -> int:
        """
        Increment the request counter for the current window.

        If the window has changed since the last call the counter resets to 1
        before returning.

        Returns:
            The updated counter value for the current window.
        """
        with self._lock:
            self._maybe_reset()
            self._count += 1
            return self._count

    def count(self) -> int:
        """
        Return the current request count for the active window.

        Resets automatically if the window has rolled over.
        """
        with self._lock:
            self._maybe_reset()
            return self._count

    def reset(self) -> None:
        """Force-reset the counter and start a fresh window from now."""
        with self._lock:
            self._count = 0
            self._window_index = self._current_window_index()

    def is_allowed(self) -> bool:
        """
        Check whether a new request is within the limit for the current window.

        Does *not* increment the counter — call :meth:`increment` to record
        the request after a successful check.

        Returns:
            True if ``count < max_requests``, False otherwise.
        """
        with self._lock:
            self._maybe_reset()
            return self._count < self._max_requests

    def time_until_reset(self) -> float:
        """
        Return the number of seconds until the current window expires and the
        counter resets.
        """
        now = time.monotonic()
        window_index = self._current_window_index()
        next_window_start = (window_index + 1) * self._window_seconds
        # Convert window index back to absolute time using the same baseline.
        elapsed_in_window = now - (window_index * self._window_seconds)
        return max(0.0, self._window_seconds - elapsed_in_window)

    # ------------------------------------------------------------------
    # Introspection helpers
    # ------------------------------------------------------------------

    @property
    def max_requests(self) -> int:
        """Maximum requests allowed per window."""
        return self._max_requests

    @property
    def window_seconds(self) -> float:
        """Length of each fixed window in seconds."""
        return self._window_seconds

    def remaining(self) -> int:
        """Return the number of requests still allowed in the current window."""
        with self._lock:
            self._maybe_reset()
            return max(0, self._max_requests - self._count)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _current_window_index(self) -> int:
        """Return an integer index identifying the current window slot."""
        return math.floor(time.monotonic() / self._window_seconds)

    def _maybe_reset(self) -> None:
        """Reset the counter if the window has rolled over. Caller must hold lock."""
        current = self._current_window_index()
        if current != self._window_index:
            self._count = 0
            self._window_index = current

    def __repr__(self) -> str:
        return (
            f"FixedWindow(max_requests={self._max_requests}, "
            f"window_seconds={self._window_seconds}, "
            f"count={self._count})"
        )
