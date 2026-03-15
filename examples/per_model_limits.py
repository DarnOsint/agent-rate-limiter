"""
Per-model rate limiting example using LimiterManager.

Demonstrates how to configure distinct rate limits for different AI models
and enforce all of them simultaneously before issuing an API call.

Run with:  python examples/per_model_limits.py
"""

import time
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent_rate_limiter import LimiterManager, RateLimiterConfig, BackoffStrategy


# ---------------------------------------------------------------------------
# Model catalogue with individual limit profiles
# ---------------------------------------------------------------------------

MODEL_LIMITS = {
    # OpenAI GPT-4o — strict token-bucket, low burst
    "gpt-4o": RateLimiterConfig(
        algorithm="token_bucket",
        rate=3.0,
        capacity=10.0,
    ),
    # Claude 3.5 Sonnet — sliding window, 10 req / 60 s
    "claude-3-5-sonnet": RateLimiterConfig(
        algorithm="sliding_window",
        max_requests=10,
        window_seconds=60.0,
    ),
    # Gemini 1.5 Pro — fixed window, 5 req / 30 s
    "gemini-1.5-pro": RateLimiterConfig(
        algorithm="fixed_window",
        max_requests=5,
        window_seconds=30.0,
    ),
    # Global / cross-model guard — token bucket, generous burst
    "global": RateLimiterConfig(
        algorithm="token_bucket",
        rate=20.0,
        capacity=100.0,
    ),
}


# ---------------------------------------------------------------------------
# Build the manager
# ---------------------------------------------------------------------------

def build_manager() -> LimiterManager:
    manager = LimiterManager()
    backoff = BackoffStrategy(base_delay=0.5, max_delay=30.0, multiplier=2.0, jitter_range=0.25)
    for name, config in MODEL_LIMITS.items():
        manager.add_limiter(name, config, backoff=backoff)
    return manager


# ---------------------------------------------------------------------------
# Simulated agent call
# ---------------------------------------------------------------------------

def agent_call(manager: LimiterManager, model: str, user_id: str, prompt: str) -> None:
    """
    Attempt to call *model* on behalf of *user_id*.

    Checks both the model-specific limiter and the global limiter before
    proceeding.
    """
    keys = {model: user_id, "global": user_id}

    if not manager.check_all(keys):
        model_remaining = manager.get(model).get_remaining(user_id)
        global_remaining = manager.get("global").get_remaining(user_id)
        print(
            f"  [{model}] DENIED for {user_id!r}  "
            f"| model remaining: {model_remaining:.1f}  "
            f"| global remaining: {global_remaining:.1f}"
        )
        return

    manager.record_all(keys)
    model_remaining = manager.get(model).get_remaining(user_id)
    global_remaining = manager.get("global").get_remaining(user_id)
    print(
        f"  [{model}] OK     for {user_id!r}  "
        f"| model remaining: {model_remaining:.1f}  "
        f"| global remaining: {global_remaining:.1f}  "
        f"| prompt: {prompt!r}"
    )


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------

def scenario_single_user(manager: LimiterManager) -> None:
    print("\n" + "=" * 70)
    print("Scenario 1 — Single user hammering gpt-4o (burst of 12 requests)")
    print("=" * 70)
    for i in range(1, 13):
        agent_call(manager, "gpt-4o", "user-alice", f"question {i}")


def scenario_multi_model(manager: LimiterManager) -> None:
    print("\n" + "=" * 70)
    print("Scenario 2 — Multiple users across multiple models")
    print("=" * 70)
    calls = [
        ("gpt-4o",           "user-alice",  "What is 2+2?"),
        ("claude-3-5-sonnet","user-bob",    "Summarise this document."),
        ("gemini-1.5-pro",   "user-alice",  "Translate to French."),
        ("claude-3-5-sonnet","user-alice",  "Write unit tests."),
        ("gpt-4o",           "user-bob",    "Debug this code."),
        ("gemini-1.5-pro",   "user-bob",    "Generate an image prompt."),
        ("gpt-4o",           "user-alice",  "Explain quantum computing."),
        ("claude-3-5-sonnet","user-bob",    "Draft an email."),
    ]
    for model, user, prompt in calls:
        agent_call(manager, model, user, prompt)


def scenario_stats(manager: LimiterManager) -> None:
    print("\n" + "=" * 70)
    print("Scenario 3 — Manager statistics snapshot")
    print("=" * 70)
    stats = manager.get_stats()
    for limiter_name, info in stats.items():
        print(f"\n  {limiter_name}  (algorithm: {info['algorithm']})")
        if info["tracked_keys"]:
            for key in info["tracked_keys"]:
                remaining = info["remaining"][key]
                print(f"    key={key!r}  remaining={remaining:.1f}")
        else:
            print("    (no requests recorded yet)")


def scenario_global_cap(manager: LimiterManager) -> None:
    print("\n" + "=" * 70)
    print("Scenario 4 — Global limiter acts as a safety cap")
    print("=" * 70)

    # Burn the global limiter for user-charlie down by direct manipulation.
    global_limiter = manager.get("global")
    # Consume almost all tokens for user-charlie.
    for _ in range(98):
        global_limiter.record("user-charlie")

    print(
        f"  Global remaining for user-charlie: "
        f"{global_limiter.get_remaining('user-charlie'):.1f}"
    )

    # Now model-level check passes but global check should block at 3 more.
    for i in range(1, 5):
        agent_call(manager, "claude-3-5-sonnet", "user-charlie", f"request {i}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    manager = build_manager()

    scenario_single_user(manager)
    scenario_multi_model(manager)
    scenario_stats(manager)
    scenario_global_cap(manager)

    print("\nDone.")
