## 💖 Support This Project — Donations Keep It Free!

Built for the developer and AI agent community. If this saved you hours of work, please consider donating:

- **Bitcoin (BTC):** `bc1pzwa89e05x3ym25729tdduc0t77ktpe2xf24mwlw6ryamx3dz6v9q478eul`
- **Solana (SOL):** `DScse4Skd1JpW3sc7RrdMeJdZVkUpXw6X98B28Uv9Gmp`

Every contribution keeps this project free and actively maintained. Thank you! 🙏

---

# agent-rate-limiter

A rate limiting library for AI agent API calls — token bucket, sliding window, per-model limits, and burst handling.

Designed for developers building autonomous agents, LLM pipelines, and multi-model orchestration layers where respecting provider rate limits is critical.

---

## Features

- **Token Bucket** — smooth average rate with configurable burst capacity
- **Sliding Window** — accurate rolling-window counter; eliminates boundary burst spikes
- **Fixed Window** — lowest overhead; simple counter reset per time slice
- **Per-model / per-key limits** — each unique key (`"gpt-4o"`, `"user-abc"`, etc.) tracked independently
- **LimiterManager** — manage multiple named limiters and enforce all of them before a single API call
- **BackoffStrategy** — exponential, linear, and jitter backoff with sensible presets
- **Thread-safe** — all internals are protected with `threading.Lock`
- **Zero external runtime dependencies** beyond `pydantic>=2.0`

---

## Installation

```bash
pip install agent-rate-limiter
```

Or from source:

```bash
git clone https://github.com/DarnOsint/agent-rate-limiter.git
cd agent-rate-limiter
pip install -r requirements.txt
```

---

## Quick Start

### Token Bucket

```python
from agent_rate_limiter import RateLimiter, RateLimiterConfig

config = RateLimiterConfig(
    algorithm="token_bucket",
    rate=5.0,      # 5 tokens/second refill rate
    capacity=20.0, # burst up to 20 requests
)
limiter = RateLimiter(config=config)

if limiter.check("gpt-4o"):
    limiter.record("gpt-4o")
    # ... make your API call ...
else:
    waited = limiter.wait_if_needed("gpt-4o")
    limiter.record("gpt-4o")
    print(f"Waited {waited:.2f}s before proceeding")
```

### Sliding Window

```python
from agent_rate_limiter import RateLimiter, RateLimiterConfig

config = RateLimiterConfig(
    algorithm="sliding_window",
    max_requests=60,    # max 60 requests
    window_seconds=60.0 # per rolling 60-second window
)
limiter = RateLimiter(config=config)

if limiter.check_and_record("user-alice"):
    print("Request allowed:", limiter.get_remaining("user-alice"), "left in window")
```

### Fixed Window

```python
from agent_rate_limiter import RateLimiter, RateLimiterConfig

config = RateLimiterConfig(
    algorithm="fixed_window",
    max_requests=100,
    window_seconds=3600.0  # 100 requests per hour
)
limiter = RateLimiter(config=config)
```

---

## Per-Model Limits with LimiterManager

The `LimiterManager` lets you define separate rate limit profiles for different models and enforce all of them simultaneously.

```python
from agent_rate_limiter import LimiterManager, RateLimiterConfig

manager = LimiterManager()

# Register per-model limits
manager.add_limiter("gpt-4o", RateLimiterConfig(
    algorithm="token_bucket", rate=3.0, capacity=10.0
))
manager.add_limiter("claude-3-5-sonnet", RateLimiterConfig(
    algorithm="sliding_window", max_requests=10, window_seconds=60.0
))
manager.add_limiter("global", RateLimiterConfig(
    algorithm="token_bucket", rate=20.0, capacity=100.0
))

# Check and record across all relevant limiters
user = "user-alice"
model = "gpt-4o"
keys = {model: user, "global": user}

if manager.check_all(keys):
    manager.record_all(keys)
    # ... make API call ...
else:
    print("Rate limited on one or more limiters")

# Inspect remaining capacity
stats = manager.get_stats()
for name, info in stats.items():
    print(name, info)
```

---

## Backoff Strategy

```python
from agent_rate_limiter import BackoffStrategy

# Built-in presets
backoff = BackoffStrategy.default()      # base=1s, max=60s, multiplier=2
backoff = BackoffStrategy.aggressive()   # base=0.5s, max=30s, multiplier=3
backoff = BackoffStrategy.conservative() # base=2s, max=120s, multiplier=1.5

# Custom
backoff = BackoffStrategy(
    base_delay=1.0,
    max_delay=60.0,
    multiplier=2.0,
    jitter_range=0.5
)

# Compute delays without sleeping
for attempt in range(6):
    delay = backoff.get_wait_time(attempt)  # exponential + jitter
    print(f"Attempt {attempt}: wait {delay:.2f}s")

# Or block directly
backoff.sleep(attempt=2)
```

---

## API Reference

### `RateLimiterConfig`

| Field | Type | Default | Description |
|---|---|---|---|
| `algorithm` | `str` | `"token_bucket"` | `"token_bucket"`, `"sliding_window"`, or `"fixed_window"` |
| `rate` | `float` | `10.0` | Token-bucket: tokens per second |
| `capacity` | `float` | `50.0` | Token-bucket: max burst capacity |
| `max_requests` | `int` | `60` | Window algorithms: max requests per window |
| `window_seconds` | `float` | `60.0` | Window algorithms: window length in seconds |
| `max_retries` | `int` | `10` | Max retries in `wait_if_needed` |

### `RateLimiter`

| Method | Description |
|---|---|
| `check(key)` | Returns `True` if a request is allowed; does not record it |
| `record(key)` | Records a request (consumes token / increments counter) |
| `check_and_record(key)` | Atomically checks and records; returns `True` if allowed |
| `wait_if_needed(key)` | Blocks until allowed; returns seconds waited |
| `get_remaining(key)` | Returns remaining capacity (tokens or request slots) |
| `reset(key)` | Resets state for this key |
| `get_all_keys()` | Lists all keys currently tracked |
| `remove(key)` | Removes all state for this key |

### `LimiterManager`

| Method | Description |
|---|---|
| `add_limiter(name, config, backoff)` | Register a named limiter |
| `get(name)` | Retrieve a limiter by name |
| `remove_limiter(name)` | Unregister a limiter |
| `list_limiters()` | Return sorted list of registered names |
| `check_all(keys)` | `True` only if all named limiters allow their key |
| `record_all(keys)` | Record a request in all named limiters |
| `get_stats()` | Snapshot of all limiter states |
| `reset_all(key)` | Reset *key* across all limiters |

### `BackoffStrategy`

| Method | Description |
|---|---|
| `exponential(attempt)` | `base * multiplier^attempt`, capped at `max_delay` |
| `linear(attempt)` | `base * (attempt + 1)`, capped at `max_delay` |
| `jitter(delay)` | Add uniform random noise to a delay value |
| `get_wait_time(attempt)` | Exponential + jitter — recommended for retry loops |
| `sleep(attempt)` | Block for `get_wait_time(attempt)` seconds |
| `sleep_linear(attempt)` | Block for linear + jitter seconds |

### Algorithm Classes

#### `TokenBucket(rate, capacity)`
| Method | Description |
|---|---|
| `consume(tokens)` | Attempt to consume tokens; returns `True` if successful |
| `refill()` | Add tokens based on elapsed time |
| `get_tokens()` | Current token count (triggers refill) |
| `set_rate(rate)` | Update the replenishment rate |
| `set_capacity(capacity)` | Update the burst capacity |
| `time_until_tokens(tokens)` | Estimated seconds until N tokens available |

#### `SlidingWindow(max_requests, window_seconds)`
| Method | Description |
|---|---|
| `add_request()` | Record a request at the current time |
| `count_in_window()` | Number of requests in the current window |
| `is_allowed()` | `True` if below the request limit |
| `get_window_start()` | Monotonic timestamp of the window start |
| `time_until_allowed()` | Seconds until the next slot opens |
| `reset()` | Clear all recorded timestamps |

#### `FixedWindow(max_requests, window_seconds)`
| Method | Description |
|---|---|
| `increment()` | Increment counter; auto-resets if window has rolled |
| `count()` | Current request count in active window |
| `is_allowed()` | `True` if below the request limit |
| `time_until_reset()` | Seconds until the window resets |
| `remaining()` | Requests still available in the current window |
| `reset()` | Force-reset the counter |

---

## Examples

```bash
python examples/basic_rate_limit.py   # token bucket, sliding window, fixed window, backoff
python examples/per_model_limits.py   # LimiterManager with multiple models and users
```

---

## Project Layout

```
agent-rate-limiter/
├── agent_rate_limiter/
│   ├── __init__.py
│   ├── limiter.py              # RateLimiter + RateLimiterConfig
│   ├── manager.py              # LimiterManager
│   ├── backoff.py              # BackoffStrategy
│   └── algorithms/
│       ├── __init__.py
│       ├── token_bucket.py
│       ├── sliding_window.py
│       └── fixed_window.py
├── examples/
│   ├── basic_rate_limit.py
│   └── per_model_limits.py
├── requirements.txt
├── LICENSE
└── README.md
```

---

## License

MIT License — Copyright (c) 2025 DarnOsint. See [LICENSE](LICENSE) for full text.
