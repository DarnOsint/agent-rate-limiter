"""
Backoff strategies for retrying rate-limited requests.

Provides exponential, linear, and jitter-based delays so agents can
back off gracefully when a rate limit is hit without hammering the API.
"""

import random
import time


class BackoffStrategy:
    """
    Collection of back-off delay calculators.

    All delay values are in seconds. Pass an instance to a retry loop or
    use the class methods directly — they are all regular methods so you
    can subclass and override individual strategies as needed.

    Args:
        base_delay: Starting delay in seconds (default 1.0).
        max_delay: Maximum delay cap in seconds (default 60.0).
        multiplier: Growth factor used by :meth:`exponential` (default 2.0).
        jitter_range: Half-width of the uniform jitter band (default 0.5).
    """

    def __init__(
        self,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        multiplier: float = 2.0,
        jitter_range: float = 0.5,
    ) -> None:
        if base_delay <= 0:
            raise ValueError("base_delay must be positive")
        if max_delay < base_delay:
            raise ValueError("max_delay must be >= base_delay")
        if multiplier <= 1:
            raise ValueError("multiplier must be > 1")
        if jitter_range < 0:
            raise ValueError("jitter_range must be non-negative")

        self.base_delay = base_delay
        self.max_delay = max_delay
        self.multiplier = multiplier
        self.jitter_range = jitter_range

    # ------------------------------------------------------------------
    # Core strategies
    # ------------------------------------------------------------------

    def exponential(self, attempt: int) -> float:
        """
        Return an exponentially growing delay.

        ``delay = min(base_delay * multiplier ** attempt, max_delay)``

        Args:
            attempt: Zero-based attempt number (0 = first retry).

        Returns:
            Delay in seconds, capped at *max_delay*.
        """
        if attempt < 0:
            raise ValueError("attempt must be >= 0")
        delay = self.base_delay * (self.multiplier ** attempt)
        return min(delay, self.max_delay)

    def linear(self, attempt: int) -> float:
        """
        Return a linearly growing delay.

        ``delay = min(base_delay * (attempt + 1), max_delay)``

        Args:
            attempt: Zero-based attempt number.

        Returns:
            Delay in seconds, capped at *max_delay*.
        """
        if attempt < 0:
            raise ValueError("attempt must be >= 0")
        delay = self.base_delay * (attempt + 1)
        return min(delay, self.max_delay)

    def jitter(self, delay: float) -> float:
        """
        Add uniform random jitter to *delay* to reduce thundering-herd effects.

        The returned value is in ``[delay - jitter_range, delay + jitter_range]``
        clamped to ``[0, max_delay]``.

        Args:
            delay: Base delay to apply jitter to (in seconds).

        Returns:
            Jittered delay in seconds.
        """
        noise = random.uniform(-self.jitter_range, self.jitter_range)
        return max(0.0, min(self.max_delay, delay + noise))

    def get_wait_time(self, attempt: int) -> float:
        """
        Return the recommended wait time for a given attempt with jitter applied.

        Combines :meth:`exponential` and :meth:`jitter` — the default strategy
        recommended for most agent retry loops.

        Args:
            attempt: Zero-based attempt number.

        Returns:
            Jittered exponential delay in seconds.
        """
        base = self.exponential(attempt)
        return self.jitter(base)

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------

    def sleep(self, attempt: int) -> float:
        """
        Block for the recommended wait time and return the actual duration slept.

        Useful for simple retry loops where you want the backoff logic handled
        in a single call.

        Args:
            attempt: Zero-based attempt number.

        Returns:
            Seconds slept.
        """
        wait = self.get_wait_time(attempt)
        time.sleep(wait)
        return wait

    def sleep_linear(self, attempt: int) -> float:
        """
        Block using a linear + jitter delay and return the duration slept.

        Args:
            attempt: Zero-based attempt number.

        Returns:
            Seconds slept.
        """
        wait = self.jitter(self.linear(attempt))
        time.sleep(wait)
        return wait

    # ------------------------------------------------------------------
    # Class-level convenience constructors
    # ------------------------------------------------------------------

    @classmethod
    def default(cls) -> "BackoffStrategy":
        """Return a BackoffStrategy with sensible defaults for AI API calls."""
        return cls(base_delay=1.0, max_delay=60.0, multiplier=2.0, jitter_range=0.5)

    @classmethod
    def aggressive(cls) -> "BackoffStrategy":
        """Return a fast-climbing strategy for low-latency retry scenarios."""
        return cls(base_delay=0.5, max_delay=30.0, multiplier=3.0, jitter_range=0.25)

    @classmethod
    def conservative(cls) -> "BackoffStrategy":
        """Return a slow-climbing strategy to minimise API pressure."""
        return cls(base_delay=2.0, max_delay=120.0, multiplier=1.5, jitter_range=1.0)

    def __repr__(self) -> str:
        return (
            f"BackoffStrategy(base_delay={self.base_delay}, "
            f"max_delay={self.max_delay}, multiplier={self.multiplier}, "
            f"jitter_range={self.jitter_range})"
        )
