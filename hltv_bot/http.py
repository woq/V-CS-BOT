from __future__ import annotations

import logging
import time
from urllib.parse import urlparse

from hltv_bot.ratelimit import Gap

log = logging.getLogger("hltv_bot.http")

# www.hltv.org HTML (list + match page).
# LIVE polling is 1–1.5s, so this floor has to sit at or under that clock.
# Cloudflare and network errors still add the adaptive backoff in bot.py.
_HTML_GAP = Gap()
HTML_MIN_GAP = 1.0
# A challenge inside the keeper tab is often a stale __cf_bm.
# Reload the tab and retry once, but never more than this often.
CHROME_RELOAD_GAP = 90.0
_last_chrome_reload = 0.0


class CloudflareError(RuntimeError):
    def __init__(self, status: int, url: str, hint: str = ""):
        super().__init__(f"Cloudflare {status} on {url} {hint}".strip())
        self.status = status
        self.url = url


def cf_hint() -> str:
    """What an admin can do after Cloudflare blocks a page fetch."""
    return "Chrome 标签页被拦：重载没用就 SSH noVNC 过 Turnstile，不要重启 hltv-chrome"


def _reload_keeper_once() -> bool:
    """Reload the keeper tab after a challenge. At most once per CHROME_RELOAD_GAP."""
    global _last_chrome_reload
    now = time.monotonic()
    if _last_chrome_reload and now - _last_chrome_reload < CHROME_RELOAD_GAP:
        return False
    _last_chrome_reload = now
    try:
        from hltv_bot.cdp import reload_keeper_page

        reload_keeper_page()
        return True
    except Exception as e:
        log.debug("keeper reload after challenge failed: %s", e)
        return False


def _hltv_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "hltv.org" or host.endswith(".hltv.org")


def _check_chrome_reply(url: str, status: int, body: bytes, hdrs: dict[str, str]) -> tuple[int, bytes, dict[str, str]]:
    log.debug(
        "http GET %s via=chrome status=%s bytes=%s cf=%s",
        url,
        status,
        len(body or b""),
        hdrs.get("cf-mitigated") or hdrs.get("cf-ray"),
    )
    if status in (403, 429) or hdrs.get("cf-mitigated") == "challenge":
        raise CloudflareError(status, url, hdrs.get("cf-mitigated", ""))
    head = (body or b"")[:2000]
    if b"Just a moment" in head:
        raise CloudflareError(status or 403, url, "challenge-html")
    if status >= 400:
        raise RuntimeError(f"chrome fetch HTTP {status} {url}")
    return status, body, hdrs


def _via_chrome(url: str, timeout: float) -> tuple[int, bytes, dict[str, str]]:
    from hltv_bot.cdp import fetch_via_chrome

    status, body, hdrs = fetch_via_chrome(url, timeout=timeout)
    try:
        return _check_chrome_reply(url, status, body, hdrs)
    except CloudflareError:
        # A long-lived tab's __cf_bm goes stale. One reload usually clears it.
        if not _reload_keeper_once():
            raise
    log.info("challenge in keeper tab, retrying after reload url=%s", url)
    time.sleep(2.0)
    status, body, hdrs = fetch_via_chrome(url, timeout=timeout)
    return _check_chrome_reply(url, status, body, hdrs)


def request(
    url: str,
    *,
    method: str = "GET",
    timeout: float = 25.0,
) -> tuple[int, bytes, dict[str, str]]:
    """GET an hltv.org page inside the keeper tab."""
    if method.upper() != "GET":
        raise RuntimeError(f"keeper tab fetch only supports GET {url}")
    if not _hltv_host(url):
        raise RuntimeError(f"keeper tab fetch only supports hltv.org {url}")
    waited = _HTML_GAP.sleep(HTML_MIN_GAP)
    if waited:
        log.debug("html gap slept %.2fs", waited)
    return _via_chrome(url, timeout)
