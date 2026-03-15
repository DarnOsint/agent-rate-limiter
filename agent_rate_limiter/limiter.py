"""
High-level RateLimiter interface.

Wraps one of the available algorithm backends and exposes a unified API for
checking, recording, and waiting on rate limits keyed by an arbitrary string
(e.g. model name, user ID, endpoint).
"""

from __future__ import annotations

import time
import threading
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from agent_rate_limiter.algorithms.token_bucket import TokenBucket
from agent_rate_limiter.algorithms.sliding_window import SlidingWindow
from agent_rate_limiter.algorithms.fixed_window import FixedWindow
from agent_rate_limiter.backoff import BackoffStrategy


AlgorithmType = Literal["token_bucket", "sliding_window", "fixed_window"]


class RateLimiterConfig(BaseModel):
    """
    Configuration for a :class:`RateLimiter` instance.

    Attributes:
        algorithm: Which algorithm to use.
        rate: Token-bucket tokens per second (token_bucket only).
        capacity: Token-bucket burst capacity (token_bucket only).
        max_requests: Maximum requests per window (sliding/fixed window).
        window_seconds: Window length in seconds (sliding/fixed window).
        max_retries: Maximum number of retries in :meth:`RateLimiter.wait_if_needed`.
        backoff: BackoffStrategy to use when waiting.
    """

    algorithm: AlgorithmType = "token_bucket"
    rate: float = Field(default=10.0, gt=0)
    capacity: float = Field(default=50.0, gt=0)
    max_requests: int = Field(default=60, gt=0)
    window_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=10, ge=1)

    model_config = {"arbitrary_types_allowed": True}


class RateLimiter:
    """
    Unified rate limiter that supports per-key limits backed by a
    configurable algorithm.

    Each unique *key* gets its own independent algorithm instance so you
    can track limits for different models, users, or endpoints with one
    :class:`RateLimiter` object.

    Args:
        config: :class:`RateLimiterConfig` controlling the algorithm and
            parameters. Defaults to a token-bucket limiter (10 req/s,
            burst 50).
        backoff: :class:`BackoffStrategy` used by :meth:`wait_if_needed`.
            Defaults to :meth:`BackoffStrategy.default`.

    Example::

        limiter = RateLimiter()
        if limiter.check("gpt-4o"):
            limiter.record("gpt-4o")
            # … make API call …
        else:
            limiter.wait_if_needed("gpt-4o")
    """

    def __init__(
        self,
        config: Optional[RateLimiterConfig] = None,
        backoff: Optional[BackoffStrategy] = None,
    ) -> None:
        self._config = config or RateLimiterConfig()
        self._backoff = backoff or BackoffStrategy.default()
        self._backends: Dict[str, Any] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------

    def check(self, key: str) -> bool:
        """
        Check whether a request is allowed for *key* without recording it.

        Args:
            key: Arbitrary string identifier (e.g. ``"gpt-4o"``).

        Returns:
            True if the request is within the rate limit, False otherwise.
        """
        backend = self._get_or_create(key)
        cfg = self._config

        if cfg.algorithm == "token_bucket":
            return backend.get_tokens() >= 1.0
        elif cfg.algorithm == "sliding_window":
            return backend.is_allowed()
        else:  # fixed_window
            return backend.is_allowed()

    def wait_if_needed(self, key: str) -> float:
        """
        Block until a request is allowed for *key*, then return the total
        seconds waited.

        Uses the configured :class:`BackoffStrategy` between attempts. Raises
        :class:`RuntimeError` if the maximum retry count is exceeded without
        the limit clearing.

        Args:
            key: Arbitrary string identifier.

        Returns:
            Total seconds waited (0.0 if no waiting was required).

        Raises:
            RuntimeError: If *max_retries* attempts are exhausted.
        """
        total_waited = 0.0
        for attempt in range(self._config.max_retries):
            if self.check(key):
                return total_waited
            wait = self._backoff.get_wait_time(attempt)
            time.sleep(wait)
            total_waited += wait

        # One final check after the last sleep.
        if self.check(key):
            return total_waited

        raise RuntimeError(
            f"Rate limit for '{key}' not cleared after "
            f"{self._config.max_retries} retries ({total_waited:.1f}s waited)."
        )

    def record(self, key: str) -> None:
        """
        Record that a request was made for *key*.

        For token-bucket this consumes one token. For window-based algorithms
        it increments the counter.

        Args:
            key: Arbitrary string identifier.
        """
        backend = self._get_or_create(key)
        cfg = self._config

        if cfg.algorithm == "token_bucket":
            backend.consume(1.0)
        elif cfg.algorithm == "sliding_window":
            backend.add_request()
        else:  # fixed_window
            backend.increment()

    def get_remaining(self, key: str) -> float:
        """
        Return the remaining capacity for *key*.

        - Token bucket: remaining tokens.
        - Sliding window: remaining requests in the current window.
        - Fixed window: remaining requests in the current window.

        Args:
            key: Arbitrary string identifier.

        Returns:
            Remaining capacity as a float. For discrete algorithms this will
            be a non-negative integer cast to float.
        """
        backend = self._get_or_create(key)
        cfg = self._config

        if cfg.algorithm == "token_bucket":
            return backend.get_tokens()
        elif cfg.algorithm == "sliding_window":
            remaining = cfg.max_requests - backend.count_in_window()
            return float(max(0, remaining))
        else:  # fixed_window
            return float(backend.remaining())

    def reset(self, key: str) -> None:
        """
        Reset the rate limit state for *key*.

        For token bucket this refills the bucket to capacity. For window
        algorithms the counter is cleared.

        Args:
            key: Arbitrary string identifier.
        """
        with self._lock:
            if key not in self._backends:
                return
            backend = self._backends[key]
            cfg = self._config

            if cfg.algorithm == "token_bucket":
                backend.set_capacity(backend.capacity)  # triggers a refill
                # Force-fill by setting internal token count directly.
                backend._tokens = backend.capacity
                backend._last_refill = time.monotonic()
            elif cfg.algorithm == "sliding_window":
                backend.reset()
            else:  # fixed_window
                backend.reset()

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------

    def check_and_record(self, key: str) -> bool:
        """
        Atomically check and record a request for *key*.

        Returns True and records the request if allowed, otherwise returns
        False without recording.

        Args:
            key: Arbitrary string identifier.
        """
        if self.check(key):
            self.record(key)
            return True
        return False

    def get_all_keys(self) -> list[str]:
        """Return a list of all keys currently tracked by this limiter."""
        with self._lock:
            return list(self._backends.keys())

    def remove(self, key: str) -> None:
        """Remove all state for *key*."""
        with self._lock:
            self._backends.pop(key, None)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_or_create(self, key: str) -> Any:
        """Return the backend for *key*, creating it if necessary."""
        with self._lock:
            if key not in self._backends:
                self._backends[key] = self._create_backend()
            return self._backends[key]

    def _create_backend(self) -> Any:
        cfg = self._config
        if cfg.algorithm == "token_bucket":
            return TokenBucket(rate=cfg.rate, capacity=cfg.capacity)
        elif cfg.algorithm == "sliding_window":
            return SlidingWindow(
                max_requests=cfg.max_requests,
                window_seconds=cfg.window_seconds,
            )
        else:  # fixed_window
            return FixedWindow(
                max_requests=cfg.max_requests,
                window_seconds=cfg.window_seconds,
            )

    def __repr__(self) -> str:
        return (
            f"RateLimiter(algorithm={self._config.algorithm!r}, "
            f"keys={len(self._backends)})"
        )
