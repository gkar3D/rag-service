"""Token-bucket rate limiter backed by Redis (Upstash-compatible, no Lua)."""

import time
from fastapi import HTTPException
import redis.asyncio as aioredis

_redis: aioredis.Redis | None = None


def init_redis(url: str) -> None:
    global _redis
    _redis = aioredis.from_url(url, decode_responses=True)


async def check_rate_limit(api_key: str, cost_tokens: int, limit_per_min: int) -> None:
    """Sliding-window rate limit: raises 429 if over limit."""
    if _redis is None:
        return  # Redis not configured — skip

    now = int(time.time())
    window = 60  # 1 minute window
    redis_key = f"rl:{api_key}:{now // window}"

    pipe = _redis.pipeline()
    pipe.incr(redis_key, cost_tokens)
    pipe.expire(redis_key, window * 2)
    results = await pipe.execute()

    current_total = results[0]
    if current_total > limit_per_min:
        retry_after = window - (now % window)
        raise HTTPException(
            status_code=429,
            detail={
                "error": "rate_limit_exceeded",
                "limit": limit_per_min,
                "current": current_total,
                "retry_after": retry_after,
            },
            headers={"Retry-After": str(retry_after)},
        )
