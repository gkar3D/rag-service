from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=True)

TIER_CONFIG: dict[str, dict] = {
    "free": {
        "rate_limit_tokens": 5_000,
        "models": [
            "meta-llama/llama-3.2-3b-instruct:free",
            "meta-llama/llama-3.1-8b-instruct",
            "google/gemini-flash-1.5",
        ],
        "default_model": "meta-llama/llama-3.1-8b-instruct",
    },
    "pro": {
        "rate_limit_tokens": 20_000,
        "models": [
            "meta-llama/llama-3.1-70b-instruct",
            "mistralai/mistral-7b-instruct",
            "google/gemini-pro-1.5",
            "meta-llama/llama-3.1-8b-instruct",
            "google/gemini-flash-1.5",
        ],
        "default_model": "meta-llama/llama-3.1-70b-instruct",
    },
    "enterprise": {
        "rate_limit_tokens": 100_000,
        "models": None,  # all models allowed
        "default_model": "openai/gpt-4o",
    },
}

# Parsed from env at startup — populated by settings
_API_KEYS: dict[str, str] = {}


def init_api_keys(raw: str) -> None:
    """Parse 'key:tier,key:tier,...' string into the lookup dict."""
    global _API_KEYS
    for pair in raw.split(","):
        pair = pair.strip()
        if ":" in pair:
            key, tier = pair.split(":", 1)
            _API_KEYS[key.strip()] = tier.strip()


class AuthContext(BaseModel):
    api_key: str
    tier: str
    rate_limit_tokens: int
    allowed_models: list[str] | None
    default_model: str


def get_auth(api_key: str = Security(api_key_header)) -> AuthContext:
    tier = _API_KEYS.get(api_key)
    if not tier:
        raise HTTPException(status_code=401, detail="Invalid API key")
    cfg = TIER_CONFIG.get(tier)
    if not cfg:
        raise HTTPException(status_code=403, detail=f"Unknown tier: {tier}")
    return AuthContext(
        api_key=api_key,
        tier=tier,
        rate_limit_tokens=cfg["rate_limit_tokens"],
        allowed_models=cfg["models"],
        default_model=cfg["default_model"],
    )
