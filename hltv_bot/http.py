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
# A subresource fetch can get a short-lived 403 while the keeper document
# itself is fine. Retry those before touching the page. Reloading on the
# first 403 races Page.reload (it returns before load) and pages an admin.
# Three waits, 16s total, only on the challenge path. A clean LIVE poll
# still returns on the first fetch and stays on the 1–1.5s clock.
CHALLENGE_RETRY_SLEEPS = (3.0, 5.0, 8.0)
# Reload only after those retries still fail and the keeper snapshot says
# the tab itself is a challenge. At most once per this gap.
CHROME_RELOAD_GAP = 90.0
_last_chrome_reload = 0.0


class CloudflareError(RuntimeError):
    def __init__(self, status: int, url: str, hint: str = ""):
        super().__init__(f"Cloudflare {status} on {url} {hint}".strip())
        self.status = status
        self.url = url
        self.hint = hint


def cf_hint() -> str:
    """What an admin can do after Cloudflare blocks a page fetch."""
    return "Chrome 标签页被拦：重载没用就 SSH noVNC 过 Turnstile，不要重启 hltv-chrome"


def _retryable_challenge(err: CloudflareError) -> bool:
    """403 / challenge HTML. A bare 429 is rate limit, not a tab to reload."""
    hint = (getattr(err, "hint", "") or "").lower()
    if "challenge" in hint:
        return True
    return err.status == 403


def _keeper_really_challenged() -> bool:
    """True only when the keeper thread has seen a challenge page recently."""
    try:
        from hltv_bot.keeper import keeper_tab_challenged

        return keeper_tab_challenged() is True
    except Exception:
        log.debug("keeper health unavailable", exc_info=True)
        return False


def _reload_keeper_once() -> bool:
    """Reload the keeper tab after a confirmed challenge. At most once per gap.

    Returns True only when the new document finished loading, so the retry
    fetch does not race Page.reload.
    """
    global _last_chrome_reload
    now = time.monotonic()
    if _last_chrome_reload and now - _last_chrome_reload < CHROME_RELOAD_GAP:
        return False
    try:
        from hltv_bot.cdp import reload_keeper_page, vnc_up

        if vnc_up():
            log.info("keeper reload skipped while vnc is up")
            return False
        _last_chrome_reload = now
        return bool(reload_keeper_page())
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


def _fetch_once(url: str, timeout: float) -> tuple[int, bytes, dict[str, str]]:
    from hltv_bot.cdp import fetch_via_chrome

    status, body, hdrs = fetch_via_chrome(url, timeout=timeout)
    return _check_chrome_reply(url, status, body, hdrs)


def _via_chrome(url: str, timeout: float) -> tuple[int, bytes, dict[str, str]]:
    try:
        return _fetch_once(url, timeout)
    except CloudflareError as err:
        if not _retryable_challenge(err):
            raise
        last = err
    log.info("transient challenge, retrying url=%s", url)
    for delay in CHALLENGE_RETRY_SLEEPS:
        time.sleep(delay)
        try:
            got = _fetch_once(url, timeout)
        except CloudflareError as err:
            last = err
            if not _retryable_challenge(err):
                raise
            continue
        log.info("transient challenge cleared url=%s", url)
        return got
    tab_challenged = _keeper_really_challenged()
    if tab_challenged and _reload_keeper_once():
        log.info("keeper tab challenged, retrying after reload url=%s", url)
        try:
            return _fetch_once(url, timeout)
        except CloudflareError as err:
            last = err
    log.warning("challenge remains url=%s keeper_tab_challenged=%s", url, tab_challenged)
    raise last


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
