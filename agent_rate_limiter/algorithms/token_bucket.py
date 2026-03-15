"""
Token Bucket algorithm for rate limiting.

Allows bursting up to the bucket capacity while enforcing an average
rate over time. Tokens accumulate at a fixed rate and are consumed
on each API call.
"""

import time
import threading


class TokenBucket:
    """
    A token bucket rate limiter.

    Tokens are added to the bucket at a fixed rate. Each request
    consumes one or more tokens. If insufficient tokens are available
    the request is denied until enough tokens accumulate.

    Args:
        rate: Tokens added per second.
        capacity: Maximum number of tokens the bucket can hold (burst limit).
    """

    def __init__(self, rate: float, capacity: float) -> None:
        if rate <= 0:
            raise ValueError("rate must be positive")
        if capacity <= 0:
            raise ValueError("capacity must be positive")

        self._rate = rate
        self._capacity = capacity
        self._tokens = capacity
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def consume(self, tokens: float = 1.0) -> bool:
        """
        Attempt to consume *tokens* from the bucket.

        Args:
            tokens: Number of tokens to consume (default 1).

        Returns:
            True if the tokens were available and consumed, False otherwise.
        """
        if tokens <= 0:
            raise ValueError("tokens must be positive")

        with self._lock:
            self.refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    def refill(self) -> None:
        """
        Add tokens to the bucket based on elapsed time since the last refill.

        This is called automatically by :meth:`consume` but can also be called
        explicitly to update the internal token count.
        """
        now = time.monotonic()
        elapsed = now - self._last_refill
        added = elapsed * self._rate
        self._tokens = min(self._capacity, self._tokens + added)
        self._last_refill = now

    def get_tokens(self) -> float:
        """
        Return the current number of available tokens.

        Triggers a refill before returning the count so the value reflects
        tokens that have accumulated since the last operation.
        """
        with self._lock:
            self.refill()
            return self._tokens

    def set_rate(self, rate: float) -> None:
        """
        Update the token replenishment rate.

        Args:
            rate: New rate in tokens per second. Must be positive.
        """
        if rate <= 0:
            raise ValueError("rate must be positive")
        with self._lock:
            self.refill()
            self._rate = rate

    def set_capacity(self, capacity: float) -> None:
        """
        Update the bucket capacity (burst limit).

        If the new capacity is smaller than the current token count the
        token count is clamped to the new capacity.

        Args:
            capacity: New maximum token count. Must be positive.
        """
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        with self._lock:
            self.refill()
            self._capacity = capacity
            self._tokens = min(self._tokens, capacity)

    # ------------------------------------------------------------------
    # Introspection helpers
    # ------------------------------------------------------------------

    @property
    def rate(self) -> float:
        """Current token replenishment rate (tokens/second)."""
        return self._rate

    @property
    def capacity(self) -> float:
        """Maximum bucket capacity (burst limit)."""
        return self._capacity

    def time_until_tokens(self, tokens: float = 1.0) -> float:
        """
        Estimate how many seconds until *tokens* tokens are available.

        Returns 0.0 if the tokens are already available.

        Args:
            tokens: Number of tokens needed.
        """
        with self._lock:
            self.refill()
            deficit = tokens - self._tokens
            if deficit <= 0:
                return 0.0
            return deficit / self._rate

    def __repr__(self) -> str:
        return (
            f"TokenBucket(rate={self._rate}, capacity={self._capacity}, "
            f"tokens={self._tokens:.2f})"
        )
