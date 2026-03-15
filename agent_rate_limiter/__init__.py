"""
agent-rate-limiter
==================

A rate limiting library for AI agent API calls.

Supports token bucket, sliding window, and fixed window algorithms with
per-model limits, burst handling, and configurable backoff strategies.

Quick start
-----------
Token bucket (smooth average rate + burst)::

    from agent_rate_limiter import RateLimiter, RateLimiterConfig

    limiter = RateLimiter(RateLimiterConfig(algorithm="token_bucket", rate=5, capacity=20))

    if limiter.check("gpt-4o"):
        limiter.record("gpt-4o")
        # ... make API call ...

Sliding window (strict rolling window)::

    from agent_rate_limiter import RateLimiter, RateLimiterConfig

    limiter = RateLimiter(
        RateLimiterConfig(algorithm="sliding_window", max_requests=60, window_seconds=60)
    )

Multi-model via LimiterManager::

    from agent_rate_limiter import LimiterManager, RateLimiterConfig

    manager = LimiterManager()
    manager.add_limiter("gpt-4o", RateLimiterConfig(rate=5, capacity=20))
    manager.add_limiter("global", RateLimiterConfig(rate=50, capacity=200))

    keys = {"gpt-4o": "user-abc", "global": "user-abc"}
    if manager.check_all(keys):
        manager.record_all(keys)
"""

from agent_rate_limiter.limiter import RateLimiter, RateLimiterConfig
from agent_rate_limiter.manager import LimiterManager
from agent_rate_limiter.backoff import BackoffStrategy
from agent_rate_limiter.algorithms import TokenBucket, SlidingWindow, FixedWindow

__version__ = "0.1.0"
__author__ = "DarnOsint"

__all__ = [
    "RateLimiter",
    "RateLimiterConfig",
    "LimiterManager",
    "BackoffStrategy",
    "TokenBucket",
    "SlidingWindow",
    "FixedWindow",
]
