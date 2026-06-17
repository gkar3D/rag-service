"""Langfuse tracing integration (optional — no-ops if not configured)."""

from __future__ import annotations
from contextlib import contextmanager
from typing import Any

_langfuse = None


def init_langfuse(public_key: str, secret_key: str, host: str) -> None:
    global _langfuse
    if not public_key or not secret_key:
        return
    try:
        from langfuse import Langfuse
        _langfuse = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=host,
        )
    except Exception:
        pass


class _NoopSpan:
    def end(self, **kwargs: Any) -> None:
        pass

    def update(self, **kwargs: Any) -> None:
        pass


class Trace:
    def __init__(self, name: str, **kwargs: Any):
        self._trace = None
        if _langfuse:
            try:
                self._trace = _langfuse.trace(name=name, **kwargs)
            except Exception:
                pass

    def span(self, name: str, **kwargs: Any) -> Any:
        if self._trace:
            try:
                return self._trace.span(name=name, **kwargs)
            except Exception:
                pass
        return _NoopSpan()

    def update(self, **kwargs: Any) -> None:
        if self._trace:
            try:
                self._trace.update(**kwargs)
            except Exception:
                pass
