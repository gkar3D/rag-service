"""Async SQLite cost-tracking log."""

import aiosqlite

_db_path: str = "./cost_tracking.db"


def init_tracker(path: str) -> None:
    global _db_path
    _db_path = path


async def setup_db() -> None:
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS requests (
                request_id   TEXT PRIMARY KEY,
                api_key      TEXT,
                model        TEXT,
                input_tokens  INTEGER,
                output_tokens INTEGER,
                cost_usd     REAL,
                latency_ms   INTEGER,
                ttft_ms      INTEGER,
                cache_hit    INTEGER,
                fallback_used INTEGER,
                created_at   TEXT DEFAULT (datetime('now'))
            )
            """
        )
        await db.commit()


async def get_usage_today(api_key: str) -> dict:
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT
                COUNT(*)                          AS requests,
                SUM(input_tokens)                 AS input_tokens,
                SUM(output_tokens)                AS output_tokens,
                SUM(cost_usd)                     AS cost_usd,
                SUM(cache_hit)                    AS cache_hits,
                SUM(fallback_used)                AS fallbacks,
                ROUND(AVG(latency_ms))            AS avg_latency_ms,
                ROUND(AVG(CASE WHEN cache_hit=0 THEN ttft_ms END)) AS avg_ttft_ms
            FROM requests
            WHERE api_key = ?
              AND date(created_at) = date('now')
            """,
            (api_key,),
        ) as cursor:
            row = await cursor.fetchone()

        async with db.execute(
            """
            SELECT model, COUNT(*) as cnt, SUM(cost_usd) as cost
            FROM requests
            WHERE api_key = ?
              AND date(created_at) = date('now')
            GROUP BY model
            ORDER BY cost DESC
            """,
            (api_key,),
        ) as cursor:
            models = [dict(r) for r in await cursor.fetchall()]

    r = dict(row)
    return {
        "date": "today (UTC)",
        "api_key": api_key,
        "requests": r["requests"] or 0,
        "input_tokens": r["input_tokens"] or 0,
        "output_tokens": r["output_tokens"] or 0,
        "cost_usd": round(r["cost_usd"] or 0.0, 6),
        "cache_hits": r["cache_hits"] or 0,
        "fallbacks": r["fallbacks"] or 0,
        "avg_latency_ms": r["avg_latency_ms"] or 0,
        "avg_ttft_ms": r["avg_ttft_ms"] or 0,
        "by_model": models,
    }


async def log_request(
    request_id: str,
    api_key: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    latency_ms: int,
    ttft_ms: int,
    cache_hit: bool,
    fallback_used: bool,
) -> None:
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            """
            INSERT OR REPLACE INTO requests
            (request_id, api_key, model, input_tokens, output_tokens,
             cost_usd, latency_ms, ttft_ms, cache_hit, fallback_used)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                request_id, api_key, model, input_tokens, output_tokens,
                cost_usd, latency_ms, ttft_ms,
                int(cache_hit), int(fallback_used),
            ),
        )
        await db.commit()
