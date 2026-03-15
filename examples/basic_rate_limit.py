"""
Basic rate limiting example.

Shows how to use each algorithm backend to protect a simulated AI API call.
Run with:  python examples/basic_rate_limit.py
"""

import time
import sys
import os

# Allow running directly from the repo root without installing the package.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent_rate_limiter import RateLimiter, RateLimiterConfig, BackoffStrategy


# ---------------------------------------------------------------------------
# Helper: pretend API call
# ---------------------------------------------------------------------------

def fake_api_call(model: str, prompt: str) -> str:
    """Simulate a fast AI API round-trip."""
    time.sleep(0.05)
    return f"[{model}] Response to: {prompt!r}"


# ---------------------------------------------------------------------------
# 1. Token Bucket — smooth average rate with burst allowance
# ---------------------------------------------------------------------------

def demo_token_bucket() -> None:
    print("\n" + "=" * 60)
    print("Token Bucket  (rate=5 req/s, burst capacity=10)")
    print("=" * 60)

    config = RateLimiterConfig(algorithm="token_bucket", rate=5.0, capacity=10.0)
    limiter = RateLimiter(config=config)
    key = "demo-user"

    for i in range(1, 13):
        allowed = limiter.check_and_record(key)
        remaining = limiter.get_remaining(key)
        status = "ALLOWED" if allowed else "DENIED "
        print(f"  Request {i:>2}: {status}  |  tokens remaining: {remaining:.1f}")
        if not allowed:
            print("           Waiting for tokens to refill…")
            waited = limiter.wait_if_needed(key)
            limiter.record(key)
            print(f"           Waited {waited:.2f}s — proceeding.")

    print("\nFinal token count:", limiter.get_remaining(key))


# ---------------------------------------------------------------------------
# 2. Sliding Window — rolling 10-second window, max 5 requests
# ---------------------------------------------------------------------------

def demo_sliding_window() -> None:
    print("\n" + "=" * 60)
    print("Sliding Window  (max_requests=5, window=10s)")
    print("=" * 60)

    config = RateLimiterConfig(
        algorithm="sliding_window",
        max_requests=5,
        window_seconds=10.0,
        max_retries=5,
    )
    backoff = BackoffStrategy(base_delay=0.2, max_delay=5.0, multiplier=2.0, jitter_range=0.1)
    limiter = RateLimiter(config=config, backoff=backoff)
    key = "agent-session"

    for i in range(1, 8):
        allowed = limiter.check(key)
        if allowed:
            limiter.record(key)
            remaining = limiter.get_remaining(key)
            print(f"  Request {i}: ALLOWED  |  remaining in window: {remaining:.0f}")
        else:
            remaining = limiter.get_remaining(key)
            print(f"  Request {i}: DENIED   |  remaining in window: {remaining:.0f}")


# ---------------------------------------------------------------------------
# 3. Fixed Window — 5-second window, max 3 requests
# ---------------------------------------------------------------------------

def demo_fixed_window() -> None:
    print("\n" + "=" * 60)
    print("Fixed Window  (max_requests=3, window=5s)")
    print("=" * 60)

    config = RateLimiterConfig(
        algorithm="fixed_window",
        max_requests=3,
        window_seconds=5.0,
    )
    limiter = RateLimiter(config=config)
    key = "endpoint-/api/chat"

    for i in range(1, 6):
        allowed = limiter.check(key)
        if allowed:
            limiter.record(key)
            remaining = limiter.get_remaining(key)
            print(f"  Request {i}: ALLOWED  |  remaining in window: {remaining:.0f}")
        else:
            remaining = limiter.get_remaining(key)
            print(f"  Request {i}: DENIED   |  remaining in window: {remaining:.0f}")
            print("           (window has not reset yet)")


# ---------------------------------------------------------------------------
# 4. Backoff strategy demo
# ---------------------------------------------------------------------------

def demo_backoff() -> None:
    print("\n" + "=" * 60)
    print("Backoff Strategy  (exponential + jitter)")
    print("=" * 60)

    strategies = {
        "default":      BackoffStrategy.default(),
        "aggressive":   BackoffStrategy.aggressive(),
        "conservative": BackoffStrategy.conservative(),
    }

    for name, strategy in strategies.items():
        delays = [f"{strategy.get_wait_time(a):.2f}s" for a in range(6)]
        print(f"  {name:<12}: {' | '.join(delays)}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    demo_token_bucket()
    demo_sliding_window()
    demo_fixed_window()
    demo_backoff()
    print("\nDone.")
