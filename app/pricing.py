"""Model pricing per 1M tokens (input, output) in USD."""

PRICING: dict[str, dict[str, float]] = {
    # Free/cheap tier
    "meta-llama/llama-3.2-3b-instruct:free": {"input": 0.0, "output": 0.0},
    "meta-llama/llama-3.1-8b-instruct": {"input": 0.05, "output": 0.08},
    "google/gemini-flash-1.5": {"input": 0.075, "output": 0.30},
    # Pro tier
    "mistralai/mistral-7b-instruct": {"input": 0.07, "output": 0.07},
    "meta-llama/llama-3.1-70b-instruct": {"input": 0.40, "output": 0.40},
    "google/gemini-pro-1.5": {"input": 1.25, "output": 5.00},
    # Enterprise tier
    "anthropic/claude-3.5-haiku": {"input": 1.00, "output": 5.00},
    "openai/gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "openai/gpt-4o": {"input": 5.00, "output": 15.00},
    "anthropic/claude-3.5-sonnet": {"input": 3.00, "output": 15.00},
}

DEFAULT_PRICE = {"input": 1.00, "output": 3.00}


def compute_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICING.get(model, DEFAULT_PRICE)
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
