"""
LimiterManager — manage multiple named RateLimiter instances.

Useful when your agent needs different rate limit profiles for different
models, tiers, or API providers. Define each limiter once; the manager
enforces all of them when you call :meth:`check_all`.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from agent_rate_limiter.limiter import RateLimiter, RateLimiterConfig
from agent_rate_limiter.backoff import BackoffStrategy


class LimiterManager:
    """
    Central registry for named :class:`~agent_rate_limiter.limiter.RateLimiter`
    instances.

    Each limiter is identified by a *name* (e.g. ``"gpt-4o"`` or
    ``"claude-3-5-sonnet"``). The manager exposes a unified
    :meth:`check_all` helper to verify multiple limiters at once before
    committing to an API call.

    Example::

        manager = LimiterManager()
        manager.add_limiter("gpt-4o", RateLimiterConfig(rate=5, capacity=20))
        manager.add_limiter("global", RateLimiterConfig(rate=20, capacity=100))

        keys = {"gpt-4o": "user-123", "global": "user-123"}
        if manager.check_all(keys):
            for name, key in keys.items():
                manager.get(name).record(key)
            # … make API call …
    """

    def __init__(self) -> None:
        self._limiters: Dict[str, RateLimiter] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Limiter registration
    # ------------------------------------------------------------------

    def add_limiter(
        self,
        name: str,
        config: Optional[RateLimiterConfig] = None,
        backoff: Optional[BackoffStrategy] = None,
        *,
        overwrite: bool = False,
    ) -> RateLimiter:
        """
        Register a new named limiter.

        Args:
            name: Unique identifier for this limiter (e.g. model name).
            config: Algorithm configuration. Defaults to token-bucket
                with 10 req/s and burst of 50.
            backoff: Backoff strategy for :meth:`wait_if_needed` calls.
                Defaults to :meth:`BackoffStrategy.default`.
            overwrite: If True, replace an existing limiter with the same
                name. Raises :class:`ValueError` if False and the name is
                already registered (default False).

        Returns:
            The newly created :class:`~agent_rate_limiter.limiter.RateLimiter`.

        Raises:
            ValueError: If *name* is already registered and *overwrite* is False.
        """
        with self._lock:
            if name in self._limiters and not overwrite:
                raise ValueError(
                    f"A limiter named '{name}' already exists. "
                    "Pass overwrite=True to replace it."
                )
            limiter = RateLimiter(config=config, backoff=backoff)
            self._limiters[name] = limiter
            return limiter

    def remove_limiter(self, name: str) -> None:
        """
        Remove the limiter registered under *name*.

        Silently does nothing if the name is not found.

        Args:
            name: Limiter name to remove.
        """
        with self._lock:
            self._limiters.pop(name, None)

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def get(self, name: str) -> RateLimiter:
        """
        Retrieve a registered limiter by name.

        Args:
            name: Registered limiter name.

        Returns:
            The :class:`~agent_rate_limiter.limiter.RateLimiter` instance.

        Raises:
            KeyError: If no limiter with *name* exists.
        """
        with self._lock:
            if name not in self._limiters:
                raise KeyError(f"No limiter named '{name}' is registered.")
            return self._limiters[name]

    def list_limiters(self) -> List[str]:
        """Return a sorted list of all registered limiter names."""
        with self._lock:
            return sorted(self._limiters.keys())

    def __contains__(self, name: str) -> bool:
        with self._lock:
            return name in self._limiters

    # ------------------------------------------------------------------
    # Multi-limiter operations
    # ------------------------------------------------------------------

    def check_all(self, keys: Dict[str, str]) -> bool:
        """
        Check whether *all* named limiters allow a request for their
        respective keys.

        Args:
            keys: Mapping of limiter name → request key.
                  Example: ``{"gpt-4o": "user-abc", "global": "user-abc"}``.

        Returns:
            True only if every limiter in *keys* returns True from
            :meth:`~agent_rate_limiter.limiter.RateLimiter.check`.

        Raises:
            KeyError: If a limiter name in *keys* is not registered.
        """
        for limiter_name, key in keys.items():
            limiter = self.get(limiter_name)
            if not limiter.check(key):
                return False
        return True

    def record_all(self, keys: Dict[str, str]) -> None:
        """
        Record a request in *all* named limiters for their respective keys.

        Args:
            keys: Mapping of limiter name → request key.

        Raises:
            KeyError: If a limiter name in *keys* is not registered.
        """
        for limiter_name, key in keys.items():
            self.get(limiter_name).record(key)

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------

    def get_stats(self) -> Dict[str, Any]:
        """
        Return a snapshot of statistics across all registered limiters.

        The returned dictionary has the form::

            {
                "limiter_name": {
                    "algorithm": "token_bucket",
                    "tracked_keys": ["key1", "key2"],
                    "remaining": {"key1": 42.0, "key2": 7.0},
                },
                ...
            }

        Returns:
            Nested dict of limiter names to their current state.
        """
        stats: Dict[str, Any] = {}
        with self._lock:
            snapshot = dict(self._limiters)

        for name, limiter in snapshot.items():
            tracked = limiter.get_all_keys()
            remaining = {k: limiter.get_remaining(k) for k in tracked}
            stats[name] = {
                "algorithm": limiter._config.algorithm,
                "tracked_keys": tracked,
                "remaining": remaining,
            }
        return stats

    def reset_all(self, key: str) -> None:
        """
        Reset the state for *key* in every registered limiter.

        Args:
            key: Request key to reset across all limiters.
        """
        with self._lock:
            snapshot = dict(self._limiters)
        for limiter in snapshot.values():
            limiter.reset(key)

    def __repr__(self) -> str:
        return f"LimiterManager(limiters={self.list_limiters()})"
