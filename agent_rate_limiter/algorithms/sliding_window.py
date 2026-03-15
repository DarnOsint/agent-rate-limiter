"""
Sliding Window algorithm for rate limiting.

Tracks individual request timestamps and enforces a maximum request count
within a rolling time window. More accurate than a fixed window because
it avoids the boundary burst problem.
"""

import time
import threading
from collections import deque


class SlidingWindow:
    """
    A sliding window rate limiter.

    Keeps a deque of request timestamps and counts only those that fall
    within the current window. Old entries are pruned on every operation.

    Args:
        max_requests: Maximum number of requests allowed in the window.
        window_seconds: Length of the rolling window in seconds.
    """

    def __init__(self, max_requests: int, window_seconds: float) -> None:
        if max_requests <= 0:
            raise ValueError("max_requests must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")

        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def add_request(self) -> None:
        """
        Record that a request occurred right now.

        Call this *after* a successful :meth:`is_allowed` check to log the
        request in the window.
        """
        with self._lock:
            self._prune()
            self._timestamps.append(time.monotonic())

    def count_in_window(self) -> int:
        """
        Return the number of requests recorded within the current window.

        Stale entries are pruned before counting.
        """
        with self._lock:
            self._prune()
            return len(self._timestamps)

    def is_allowed(self) -> bool:
        """
        Check whether a new request would be permitted right now.

        Does *not* record the request — call :meth:`add_request` separately
        if you want to log a successful check.

        Returns:
            True if the request count is below *max_requests*, False otherwise.
        """
        with self._lock:
            self._prune()
            return len(self._timestamps) < self._max_requests

    def get_window_start(self) -> float:
        """
        Return the UNIX timestamp (monotonic) of the start of the current window.

        The window start is defined as ``now - window_seconds``.
        """
        return time.monotonic() - self._window_seconds

    # ------------------------------------------------------------------
    # Introspection helpers
    # ------------------------------------------------------------------

    def time_until_allowed(self) -> float:
        """
        Estimate how many seconds until the next request would be permitted.

        Returns 0.0 if a request is already allowed.
        """
        with self._lock:
            self._prune()
            if len(self._timestamps) < self._max_requests:
                return 0.0
            # The oldest timestamp in the window; once it expires we free a slot.
            oldest = self._timestamps[0]
            window_start = time.monotonic() - self._window_seconds
            return max(0.0, oldest - window_start)

    @property
    def max_requests(self) -> int:
        """Maximum requests allowed within the window."""
        return self._max_requests

    @property
    def window_seconds(self) -> float:
        """Length of the sliding window in seconds."""
        return self._window_seconds

    def reset(self) -> None:
        """Clear all recorded timestamps, effectively resetting the window."""
        with self._lock:
            self._timestamps.clear()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _prune(self) -> None:
        """Remove timestamps older than the window. Caller must hold the lock."""
        cutoff = time.monotonic() - self._window_seconds
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()

    def __repr__(self) -> str:
        return (
            f"SlidingWindow(max_requests={self._max_requests}, "
            f"window_seconds={self._window_seconds}, "
            f"current_count={len(self._timestamps)})"
        )
