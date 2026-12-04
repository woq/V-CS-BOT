"""In-memory cookie jar for the frozen scoreboard client."""

from __future__ import annotations


class BrowserSession:
    def __init__(self, impersonate: str, headers: dict[str, str] | None = None, cookie: str = ""):
        self.impersonate = impersonate
        self.headers = dict(headers or {})
        self.cookie = cookie

    def as_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = dict(self.headers)
        if self.cookie:
            headers["cookie"] = self.cookie
        if extra:
            headers.update(extra)
        return headers

    def update_cookie(self, new_pairs: object) -> None:
        if not new_pairs:
            return
        pairs: dict[str, str] = {}
        for part in (self.cookie or "").split(";"):
            part = part.strip()
            if "=" in part:
                key, value = part.split("=", 1)
                pairs[key.strip()] = value.strip()
        items = getattr(new_pairs, "items", None)
        if isinstance(new_pairs, str):
            incoming = new_pairs
        elif callable(items):
            incoming = "; ".join(f"{key}={value}" for key, value in items())
        else:
            return
        for part in incoming.split(";"):
            part = part.strip()
            if "=" in part:
                key, value = part.split("=", 1)
                pairs[key.strip()] = value.strip()
        self.cookie = "; ".join(f"{key}={value}" for key, value in pairs.items() if key and value)
