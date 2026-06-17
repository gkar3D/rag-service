"""Prompt injection defense."""

import re
from fastapi import HTTPException

# Patterns that indicate injection attempts
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I),
    re.compile(r"you\s+are\s+now\s+(a\s+)?", re.I),
    re.compile(r"(system|assistant|human)\s*:\s*", re.I),
    re.compile(r"<\s*(system|instruction|prompt|context)\s*>", re.I),
    re.compile(r"</?(system|instruction|prompt|context)>", re.I),
    re.compile(r"jailbreak", re.I),
    re.compile(r"DAN\s+mode", re.I),
    re.compile(r"disregard\s+(your|all|any)\s+(previous|prior|safety)", re.I),
]

MAX_QUERY_LENGTH = 1000


def validate_query(query: str) -> str:
    if len(query) > MAX_QUERY_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Query too long: max {MAX_QUERY_LENGTH} characters",
        )
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(query):
            raise HTTPException(
                status_code=400,
                detail="Query contains disallowed patterns",
            )
    return query.strip()


def build_system_prompt(context_chunks: list[str]) -> str:
    """Wrap context in XML tags to protect from injection."""
    context = "\n\n---\n\n".join(context_chunks)
    return (
        "You are a helpful assistant that answers questions based strictly on "
        "the provided document context. If the answer is not in the context, "
        "say so clearly. Do not make up information.\n\n"
        "<context>\n"
        f"{context}\n"
        "</context>"
    )


def build_user_message(query: str) -> str:
    return f"<user_query>{query}</user_query>"
