"""Short, token-safe summaries for logs."""

from __future__ import annotations


def clip(text: object, n: int = 400) -> str:
    s = str(text).replace("\n", " ")
    if len(s) <= n:
        return s
    return s[: n - 1] + "…"
