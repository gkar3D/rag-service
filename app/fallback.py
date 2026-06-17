"""Multi-provider fallback chain with simple circuit breaker."""

import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

CIRCUIT_BREAKER_ERRORS = 5
CIRCUIT_BREAKER_WINDOW = 60  # seconds
CIRCUIT_BREAKER_COOLDOWN = 60  # seconds


@dataclass
class _CircuitState:
    errors: deque = field(default_factory=lambda: deque())
    open_until: float = 0.0


_states: dict[str, _CircuitState] = defaultdict(_CircuitState)


def record_error(provider: str) -> None:
    state = _states[provider]
    now = time.time()
    state.errors.append(now)
    # Prune old errors outside the window
    while state.errors and now - state.errors[0] > CIRCUIT_BREAKER_WINDOW:
        state.errors.popleft()
    if len(state.errors) >= CIRCUIT_BREAKER_ERRORS:
        state.open_until = now + CIRCUIT_BREAKER_COOLDOWN
        state.errors.clear()


def is_open(provider: str) -> bool:
    state = _states[provider]
    if state.open_until and time.time() < state.open_until:
        return True
    return False


def record_success(provider: str) -> None:
    state = _states[provider]
    state.errors.clear()
    state.open_until = 0.0


# Fallback chains per tier
FALLBACK_CHAINS: dict[str, list[str]] = {
    "free": [
        "meta-llama/llama-3.1-8b-instruct",
        "google/gemini-flash-1.5",
        "meta-llama/llama-3.2-3b-instruct:free",
    ],
    "pro": [
        "meta-llama/llama-3.1-70b-instruct",
        "google/gemini-pro-1.5",
        "meta-llama/llama-3.1-8b-instruct",
    ],
    "enterprise": [
        "openai/gpt-4o",
        "anthropic/claude-3.5-sonnet",
        "openai/gpt-4o-mini",
        "meta-llama/llama-3.1-70b-instruct",
    ],
}


def get_model_chain(requested_model: str, tier: str) -> list[str]:
    """Return ordered list of models to try, skipping circuit-open providers."""
    chain = FALLBACK_CHAINS.get(tier, [])
    # Put requested model first if not already
    if requested_model not in chain:
        chain = [requested_model] + chain
    else:
        idx = chain.index(requested_model)
        chain = chain[idx:] + chain[:idx]
    return [m for m in chain if not is_open(m)]
