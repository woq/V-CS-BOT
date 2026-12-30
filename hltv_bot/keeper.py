from __future__ import annotations

import html
import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any

from hltv_bot.cdp import (
    CdpUnavailable,
    DEFAULT_CDP,
    KEEPER_URL,
    close_extra_pages,
    fetch_keeper_snapshot,
    is_challenge_cdp,
    reload_keeper_page,
    vnc_up,
)
from hltv_bot.matches import CST

log = logging.getLogger("hltv_bot.keeper")

KEEPER_TICK_EVERY = 300.0
ADMIN_CHALLENGE_EVERY = 1800.0
ADMIN_CDP_DOWN_EVERY = 1800.0
# Fetch-path decisions trust the last keeper tick only while it is still fresh.
# Two missed ticks means the flag is unknown, not "healthy" and not "challenged".
KEEPER_HEALTH_MAX_AGE = KEEPER_TICK_EVERY * 2.5
_health_lock = threading.Lock()
_health_challenge: bool | None = None
_health_at = 0.0
# The matches tab is a long-lived document. Its livescore client patches rows in
# place and does not rebuild the list, so a multi-day tab keeps finished matches.
# Reload that document at a few clock anchors. Do not restart Chrome.
# Quiet list: once a day, before the 10:00 match day.
# A list that still has matches: also 01:00 (late slate) and 16:00 (evening).
QUIET_ANCHORS = ((9, 50),)
MATCH_ANCHORS = ((1, 0), (9, 50), (16, 0))
# A live game postpones the reload. Past this, refresh anyway.
LIVE_RELOAD_GRACE = 2 * 3600.0


def note_keeper_health(challenge: bool | None) -> None:
    """Remember the last keeper-tab verdict for the fetch path.

    None clears it. The fetch path must not treat a missing tick as healthy.
    """
    global _health_challenge, _health_at
    with _health_lock:
        if challenge is None:
            _health_challenge = None
            _health_at = 0.0
            return
        _health_challenge = bool(challenge)
        _health_at = time.monotonic()


def keeper_tab_challenged(max_age: float | None = None) -> bool | None:
    """True when the keeper tab itself is a challenge. None if that is unknown."""
    limit = KEEPER_HEALTH_MAX_AGE if max_age is None else max_age
    with _health_lock:
        challenge = _health_challenge
        at = _health_at
    if challenge is None or at <= 0:
        return None
    if time.monotonic() - at > limit:
        return None
    return bool(challenge)


def cdp_url_from_env(raw: str | None) -> str | None:
    """Unset → default attach URL. Explicit off → None (no keeper thread)."""
    if raw is None:
        return DEFAULT_CDP
    text = raw.strip()
    if text.lower() in {"", "0", "off", "disable", "false", "no"}:
        return None
    return text


def _alert_challenge(bot: Any, snap: Any) -> None:
    clearance = "NO"
    title = html.escape(snap.title or "")
    tab = html.escape(snap.url or "")
    caption = (
        f"<b>HLTV Chrome keeper: challenge</b>\n"
        f"title=<code>{title}</code>\n"
        f"cf_clearance={clearance}\n"
        f"tab=<code>{tab}</code>"
    )
    body = (
        caption
        + "\nDo not restart Chrome. SSH tunnel noVNC and pass Turnstile.\n"
        "<code>ssh -L 6080:127.0.0.1:6080 root@YOUR_SERVER_IP</code>"
    )
    if snap.screenshot_png:
        bot._notify_admins_photo(snap.screenshot_png, caption=caption, filename="cf-challenge.png")
    bot._notify_admins(body)


def tick_keeper(bot: Any, *, sleep: Any = None) -> None:
    sleeper = time.sleep if sleep is None else sleep
    url = bot.cdp_url or DEFAULT_CDP
    keeper_url = getattr(bot, "keeper_url", None) or KEEPER_URL
    snap = fetch_keeper_snapshot(url, keeper_url=keeper_url)
    if snap.created_new_tab and not (snap.title or "").strip():
        sleeper(15.0)
        snap = fetch_keeper_snapshot(url, keeper_url=keeper_url)
    bot.keeper_title = snap.title
    bot.keeper_url_seen = snap.url
    challenge = is_challenge_cdp(snap.title, snap.url, snap.cookies)
    bot.keeper_challenge = challenge
    bot.keeper_clearance = not challenge
    note_keeper_health(challenge)
    if challenge:
        bot.keeper_cdp = "up"
        now = time.monotonic()
        last = float(getattr(bot, "_challenge_alerted_at", 0.0) or 0.0)
        if last <= 0 or (now - last) >= ADMIN_CHALLENGE_EVERY:
            _alert_challenge(bot, snap)
            bot._challenge_alerted_at = now
        bot._was_challenge = True
        log.warning("keeper challenge title=%s", snap.title)
        return
    bot.keeper_cdp = "up"
    bot.keeper_seen_at = time.monotonic()
    bot.keeper_clearance = True
    log.debug("keeper ok title=%s", snap.title)
    if getattr(bot, "_was_challenge", False):
        bot._notify_admins("<b>HLTV Chrome keeper: clearance restored</b>")
        bot._was_challenge = False
        bot._challenge_alerted_at = 0.0
    if not vnc_up():
        keep_urls: list[str] = []
        w = getattr(bot, "watch", None)
        if w is not None and not w.stop.is_set():
            mu = str((w.meta or {}).get("url") or "")
            if mu:
                keep_urls.append(mu)
        try:
            close_extra_pages(url, keep_urls=keep_urls)
        except Exception:
            log.debug("close extra tabs skipped", exc_info=True)
    _maybe_reload_page(bot, url)


def _clock() -> datetime:
    return datetime.now(CST)


def reload_slot(now: datetime, *, has_matches: bool) -> str:
    """Id of the latest anchor at or before ``now``. ``YYYY-MM-DD HH:MM``."""
    anchors = MATCH_ANCHORS if has_matches else QUIET_ANCHORS
    now = now.astimezone(CST)
    best: datetime | None = None
    for hour, minute in anchors:
        at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if at > now:
            at -= timedelta(days=1)
        if best is None or at > best:
            best = at
    assert best is not None
    return best.strftime("%Y-%m-%d %H:%M")


def _maybe_reload_page(bot: Any, url: str) -> None:
    """Reload the matches document at the next anchor. Skip while someone is on VNC.

    The first sighting of a slot is recorded and does not refresh, so a bot
    restart does not reload Chrome's page. A later slot does. A live match
    postpones the refresh for up to LIVE_RELOAD_GRACE.
    """
    if vnc_up():
        return
    now = _clock()
    rows = list(getattr(bot, "_list_rows", None) or [])
    has_matches = any(str(row.get("id") or "") for row in rows)
    slot = reload_slot(now, has_matches=has_matches)
    if getattr(bot, "_keeper_reload_slot", None) is None:
        bot._keeper_reload_slot = slot
        log.info("keeper reload slot armed %s matches=%s", slot, has_matches)
        return
    if slot == bot._keeper_reload_slot:
        return
    live = any(str(row.get("live") or "") == "1" for row in rows)
    opened = datetime.strptime(slot, "%Y-%m-%d %H:%M").replace(tzinfo=CST)
    if live and (now - opened).total_seconds() < LIVE_RELOAD_GRACE:
        log.info("keeper reload postponed slot=%s live", slot)
        return
    log.info("keeper reload slot=%s matches=%s", slot, has_matches)
    try:
        reload_keeper_page(url)
    except Exception:
        log.warning("keeper reload failed", exc_info=True)
        return
    bot._keeper_reload_slot = slot


def _loop(bot: Any) -> None:
    stop: threading.Event = bot._keeper_stop
    every = float(getattr(bot, "tick_every", None) or KEEPER_TICK_EVERY)
    while not stop.is_set():
        quick = False
        try:
            tick_keeper(bot)
            bot._cdp_down_alerted_at = 0.0
        except CdpUnavailable as e:
            bot.keeper_cdp = "down"
            note_keeper_health(None)
            log.warning("keeper cdp down: %s", e)
            now = time.monotonic()
            last = float(getattr(bot, "_cdp_down_alerted_at", 0.0) or 0.0)
            if last <= 0 or (now - last) >= ADMIN_CDP_DOWN_EVERY:
                bot._notify_admins(
                    "<b>HLTV Chrome keeper: cdp down</b>\n"
                    "Chrome Restart=no. <code>systemctl start xvfb@99 hltv-chrome</code> "
                    "then SSH tunnel 6080 and pass Turnstile.\n"
                    f"<code>{html.escape(str(e)[:200])}</code>"
                )
                bot._cdp_down_alerted_at = now
            quick = True
        except Exception:
            log.exception("keeper tick")
            bot.keeper_cdp = "down"
            note_keeper_health(None)
            now = time.monotonic()
            last = float(getattr(bot, "_cdp_down_alerted_at", 0.0) or 0.0)
            if last <= 0 or (now - last) >= ADMIN_CDP_DOWN_EVERY:
                bot._notify_admins("<b>HLTV Chrome keeper: cdp down</b>\nkeeper tick failed")
                bot._cdp_down_alerted_at = now
            quick = True
        stop.wait(15.0 if quick else every)


def start_keeper_thread(bot: Any) -> threading.Thread | None:
    if not bot.cdp_url:
        log.info("keeper disabled")
        return None
    bot._keeper_stop = getattr(bot, "_keeper_stop", None) or threading.Event()
    t = threading.Thread(target=_loop, args=(bot,), daemon=True, name="hltv-keeper")
    t.start()
    bot._keeper_thread = t
    log.info("keeper thread started cdp=%s every=%s", bot.cdp_url, bot.tick_every)
    return t
