from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from html import escape, unescape
from pathlib import Path
from typing import Sequence

from hltv_bot.http import request

log = logging.getLogger("hltv_bot.events")

EVENTS_URL = "https://www.hltv.org/events"
_EVENTS_CACHE: dict = {"at": 0.0, "rows": []}
EVENTS_CACHE_TTL = 6 * 3600.0
CST = timezone(timedelta(hours=8))


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", unescape(text)).strip()


def country_code_to_emoji(cc: str) -> str:
    """Convert country/region code to Flag emoji."""
    if not cc:
        return ""
    cc_u = cc.upper().strip()
    if len(cc_u) == 2 and all("A" <= c <= "Z" for c in cc_u):
        return chr(ord("🇦") + ord(cc_u[0]) - ord("A")) + chr(ord("🇦") + ord(cc_u[1]) - ord("A"))
    if cc_u in ("EU", "EUROPE"):
        return "🇪🇺"
    if cc_u in ("WORLD", "INT"):
        return "🌐"
    if cc_u in ("NAM", "SAM"):
        return "🌎"
    if cc_u in ("ASIA", "OCE"):
        return "🌏"
    return ""


def is_hltv_calendar_stamp(ts: int | float | None) -> bool:
    """HLTV event-list dates are calendar days stamped near 10–11:00 UTC, not first-match times."""
    try:
        n = int(ts or 0)
    except (TypeError, ValueError):
        return False
    if n <= 0:
        return False
    utc = datetime.fromtimestamp(n, timezone.utc)
    return utc.minute == 0 and utc.second == 0 and utc.hour in {10, 11}


def event_clock(ev: dict | int | float | None) -> str:
    """Format start for cards. Calendar stamps stay date-only; first-match times keep HH:MM."""
    precise = False
    if isinstance(ev, dict):
        precise = bool(ev.get("start_precise"))
        ts = ev.get("start_ts")
    else:
        ts = ev
    try:
        n = int(ts or 0)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    dt = datetime.fromtimestamp(n, CST)
    if precise or not is_hltv_calendar_stamp(n):
        return dt.strftime("%m-%d %H:%M")
    return dt.strftime("%m-%d")


def refine_event_starts(events: Sequence[dict], matches: Sequence[dict] | None) -> list[dict]:
    """Replace calendar-day stamps with the earliest listed match start for that event."""
    earliest: dict[str, int] = {}
    for row in matches or ():
        eid = str(row.get("event_id") or "").strip()
        raw = str(row.get("unix") or "").strip()
        if not eid or not raw.isdigit():
            continue
        n = int(raw)
        if n > 10_000_000_000:
            n //= 1000
        if n <= 0:
            continue
        prev = earliest.get(eid)
        if prev is None or n < prev:
            earliest[eid] = n
    out: list[dict] = []
    for ev in events:
        item = dict(ev)
        eid = str(item.get("id") or "").strip()
        first = earliest.get(eid)
        if not first:
            out.append(item)
            continue
        listed = int(item.get("start_ts") or 0)
        if listed <= 0 or is_hltv_calendar_stamp(listed) or first < listed:
            item["start_ts"] = first
            item["start_precise"] = True
        out.append(item)
    return out


def format_event_date_range(
    start_ts: int | float | None,
    end_ts: int | float | None = 0,
    *,
    pending: str = "TBD",
    now: datetime | None = None,
) -> str:
    """Date span. Year is omitted only when the whole span is in the current year."""
    try:
        start_n = int(start_ts or 0)
    except (TypeError, ValueError):
        start_n = 0
    if start_n <= 0:
        return pending
    try:
        end_n = int(end_ts or 0)
    except (TypeError, ValueError):
        end_n = 0
    start_dt = datetime.fromtimestamp(start_n, CST)
    end_dt = None
    if end_n > 0 and end_n != start_n:
        end_dt = datetime.fromtimestamp(end_n, CST)
        if end_dt.date() == start_dt.date():
            end_dt = None
    current = (now or datetime.now(CST)).year
    show_year = start_dt.year != current or bool(end_dt and end_dt.year != current)
    fmt = "%Y-%m-%d" if show_year else "%m-%d"
    if end_dt:
        return start_dt.strftime(fmt) + " ~ " + end_dt.strftime(fmt)
    return start_dt.strftime(fmt)


def clean_event_display_name(name: str) -> str:
    """Shorten event name cleanly: Season -> S, remove redundant year."""
    s = (name or "").strip()
    s = re.sub(r"\bSeason\s+(\d+)\b", r"S\1", s, flags=re.I)
    s = re.sub(r"\s+202[4-9]\b", "", s)
    return s.strip()


_FLAGS_CACHE_DIR = Path("data/flags")
_FLAG_URL = "https://www.hltv.org/img/static/flags/30x20/{cc}.gif"
# Last good location / flag / prize per event id. The events list keeps rows
# in memory for six hours; an ongoing card often drops these fields, and a
# restart would otherwise forget the copy parsed while the event was upcoming.
_FACTS_PATH = Path("data/event_facts.json")
_PLACE_KEYS = ("location", "country_code", "prize")
_EMPTY_PRIZE = {"_", "TBA", "Other", "-"}


def _stem(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", raw or "")[:40]


def get_flag_img_html(cc: str) -> str:
    """Return an HTML <img> for a cached flag. Downloads happen in ensure_flags."""
    stem = _stem((cc or "").strip().upper())
    if not stem:
        return ""
    from hltv_bot.team_logos import data_uri_for, find_cached_stem

    path = find_cached_stem(_FLAGS_CACHE_DIR, stem)
    if path is None:
        return ""
    uri = data_uri_for(path)
    if not uri:
        return ""
    return f'<img class="flag-img" src="{uri}" alt="" />'


def ensure_flags(codes: list[str]) -> None:
    """Download missing flag images. Flags stay on disk; the set is small."""
    from hltv_bot.team_logos import download_images, find_cached_stem, save_image

    pending: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in codes:
        stem = _stem((raw or "").strip().upper())
        if not stem or stem in seen:
            continue
        seen.add(stem)
        path = find_cached_stem(_FLAGS_CACHE_DIR, stem)
        if path is not None:
            try:
                path.touch()
            except OSError:
                pass
            continue
        pending.append((stem, _FLAG_URL.format(cc=stem)))
    if not pending:
        return
    fetched = download_images([url for _, url in pending])
    for stem, url in pending:
        data = fetched.get(url)
        if not data:
            continue
        save_image(_FLAGS_CACHE_DIR, stem, data)


def format_location(loc: str, cc: str = "") -> str:
    """Format location with flag image and clean city name."""
    flag_html = get_flag_img_html(cc)
    city = (loc or "").strip()
    if "," in city:
        city = city.split(",")[0].strip()
    city = city.rstrip("|").strip()
    if city in ("-", "_", "TBA", "TBD"):
        city = ""

    if flag_html and city:
        return f"{flag_html}<span>{city}</span>"
    if flag_html:
        return flag_html
    return city or "-"


_LOGO_CACHE_DIR = Path("data/event_logos")


def event_logo_stem(event_id: str, size: str) -> str:
    """`l` is the events-list art. `s` is the small icon used everywhere else."""
    stem = _stem(str(event_id or ""))
    if not stem:
        return ""
    return f"{stem}-l" if size == "l" else f"{stem}-s"


def get_cached_logo_data_uri(event_id: str, logo_url: str = "", *, size: str = "l") -> str:
    """Return a cached event logo. A month-old file is not refreshed here."""
    del logo_url
    from hltv_bot.team_logos import data_uri_for, find_cached_stem

    stem = event_logo_stem(event_id, size)
    path = find_cached_stem(_LOGO_CACHE_DIR, stem) if stem else None
    if path is None and size == "l":
        path = find_cached_stem(_LOGO_CACHE_DIR, _stem(str(event_id or "")))
    if path is None:
        return ""
    return data_uri_for(path, touch=False)


def ensure_event_logos(pairs: list[tuple[str, str]], *, size: str = "l") -> None:
    """Cache event art by event id and size. Refresh after 30 days."""
    from hltv_bot.team_logos import EVENT_LOGO_MAX_AGE_SEC, ensure_id_logos, prune_image_dir

    prune_image_dir(_LOGO_CACHE_DIR, EVENT_LOGO_MAX_AGE_SEC)
    keyed: list[tuple[str, str]] = []
    for event_id, logo_url in pairs:
        stem = event_logo_stem(event_id, size)
        if stem:
            keyed.append((stem, unescape((logo_url or "").strip())))
    ensure_id_logos(_LOGO_CACHE_DIR, keyed, EVENT_LOGO_MAX_AGE_SEC)


def cache_event_logo(event_id: str, logo_url: str) -> str:
    """Fetch one event logo into the cache. Returns a data URI or empty string."""
    ensure_event_logos([(event_id, logo_url)])
    return get_cached_logo_data_uri(event_id)


def _place_value(key: str, value: object) -> str:
    text = _clean(str(value or ""))
    if key == "prize" and text in _EMPTY_PRIZE:
        return ""
    if key == "location":
        text = text.rstrip("|").strip()
        if text in {"-", "_", "TBA", "TBD"}:
            return ""
    return text


def _prize_from(content: str) -> str:
    for pattern in (
        r'class="[^"]*prizepool[^"]*"[^>]*title="([^"]+)"',
        r'class="[^"]*prizePoolEllipsis[^"]*"[^>]*title="([^"]+)"',
        r'class="col-value"[^>]*title="([^"]+)"',
    ):
        for match in re.finditer(pattern, content, re.I):
            prize = _place_value("prize", match.group(1))
            if prize:
                return prize
    return ""


def _place_from(content: str) -> tuple[str, str]:
    flag = re.search(r"/img/static/flags/30x20/([A-Za-z0-9_]+)\.gif", content)
    cc = flag.group(1) if flag else ""
    location = ""
    for pattern in (
        r'class="big-event-location"[^>]*>([^<]+)',
        r'class="smallCountry"[^>]*>([\s\S]*?)</span>',
    ):
        match = re.search(pattern, content)
        if not match:
            continue
        location = _place_value("location", re.sub(r"<[^>]+>", "", match.group(1)))
        if location:
            break
    return location, cc


def parse_event_place(html: str) -> dict:
    """Location, flag code, and prize from an event page header."""
    match = re.search(
        r'class="prizepool[^"]*"[^>]*title="([^"]+)"'
        r"[\s\S]{0,900}?"
        r"/img/static/flags/30x20/([A-Za-z0-9_]+)\.gif"
        r'[\s\S]{0,240}?'
        r'class="text-ellipsis">([^<]+)',
        html,
        re.I,
    )
    if not match:
        return {
            "prize": _prize_from(html),
            "location": "",
            "country_code": "",
        }
    return {
        "prize": _place_value("prize", match.group(1)),
        "country_code": match.group(2),
        "location": _place_value("location", match.group(3)),
    }


def _load_facts() -> dict:
    try:
        data = json.loads(_FACTS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_facts(facts: dict) -> None:
    _FACTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _FACTS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(facts, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(_FACTS_PATH)


def _merge_event(prev: dict, new: dict) -> None:
    """Keep the first row, and fill place fields the later card still has."""
    for key in ("name", "logo_url", *_PLACE_KEYS):
        fresh = _place_value(key, new.get(key)) if key in _PLACE_KEYS else str(new.get(key) or "").strip()
        held = _place_value(key, prev.get(key)) if key in _PLACE_KEYS else str(prev.get(key) or "").strip()
        if fresh and not held:
            prev[key] = fresh


def _fetch_event_place(url: str) -> dict:
    try:
        _status, body, _headers = request(url, timeout=20.0)
    except Exception as exc:
        log.debug("event place fetch failed url=%s err=%s", url, exc)
        return {}
    return parse_event_place(body.decode("utf-8", "replace"))


def keep_event_places(rows: list[dict], *, fetch: bool = False) -> list[dict]:
    """Fill empty place fields from disk. A Major/T1 still missing both is fetched once."""
    facts = _load_facts()
    changed = False
    fetches = 0
    for ev in rows:
        eid = str(ev.get("id") or "").strip()
        if not eid:
            continue
        saved = facts.get(eid)
        if not isinstance(saved, dict):
            saved = {}
        for key in _PLACE_KEYS:
            fresh = _place_value(key, ev.get(key))
            old = _place_value(key, saved.get(key))
            if fresh:
                ev[key] = fresh
                if saved.get(key) != fresh:
                    saved[key] = fresh
                    saved.pop("miss", None)
                    changed = True
            elif old:
                ev[key] = old
        missing = not _place_value("location", ev.get("location")) and not _place_value("prize", ev.get("prize"))
        if (
            fetch
            and missing
            and not saved.get("miss")
            and fetches < 4
            and ev.get("url")
            and classify_tier(str(ev.get("name") or "")) in {"Major", "T1"}
        ):
            found = _fetch_event_place(str(ev["url"]))
            fetches += 1
            got = False
            for key in _PLACE_KEYS:
                fresh = _place_value(key, found.get(key))
                if not fresh:
                    continue
                ev[key] = fresh
                saved[key] = fresh
                got = True
            if got:
                saved.pop("miss", None)
                log.info("event place cached id=%s", eid)
            else:
                saved["miss"] = True
            changed = True
        if saved:
            facts[eid] = saved
    if changed:
        _save_facts(facts)
    return rows


def parse_events_list(html: str) -> list[dict]:
    """Parse events from https://www.hltv.org/events page HTML."""
    events: list[dict] = []

    # 1. Ongoing events
    ongoing_holder = re.search(
        r'class="ongoing-events-holder"[\s\S]*?(?=<div class="events-holder"|<div class="big-events"|$)',
        html,
    )
    if ongoing_holder:
        for m in re.finditer(
            r'<a href="(/events/(\d+)/[^\"]+)"[^>]*class="[^\"]*ongoing-event[^\"]*"[^>]*>([\s\S]*?)</a>',
            ongoing_holder.group(0),
        ):
            href, eid, content = m.group(1), m.group(2), m.group(3)
            name_m = re.search(r'class="text-ellipsis">([^<]+)', content)
            name = _clean(name_m.group(1)) if name_m else ""
            dates = re.findall(r'data-unix="(\d+)"', content)
            start_ts = int(dates[0]) // 1000 if dates else 0
            end_ts = int(dates[1]) // 1000 if len(dates) > 1 else start_ts

            logo_m = re.search(r'<img[^>]+src="([^"]+)"', content)
            logo_url = unescape(logo_m.group(1)) if logo_m else ""

            loc, cc = _place_from(content)

            events.append(
                {
                    "id": eid,
                    "url": "https://www.hltv.org" + href,
                    "name": name,
                    "live": True,
                    "start_ts": start_ts,
                    "end_ts": end_ts,
                    "location": loc,
                    "country_code": cc,
                    "logo_url": logo_url,
                    "prize": _prize_from(content),
                }
            )

    # 2. Big events
    for m in re.finditer(
        r'<a href="(/events/(\d+)/[^\"]+)"[^>]*class="[^\"]*\bbig-event\b[^\"]*"[^>]*>([\s\S]*?)</a>',
        html,
    ):
        href, eid, content = m.group(1), m.group(2), m.group(3)
        name_m = re.search(r'class="big-event-name">([^<]+)', content)
        name = _clean(name_m.group(1)) if name_m else ""
        loc, cc = _place_from(content)
        prize = _prize_from(content)
        dates = re.findall(r'data-unix="(\d+)"', content)
        start_ts = int(dates[0]) // 1000 if dates else 0
        end_ts = int(dates[1]) // 1000 if len(dates) > 1 else start_ts

        logo_m = re.search(r'<img[^>]+src="([^"]+)"', content)
        logo_url = unescape(logo_m.group(1)) if logo_m else ""

        events.append(
            {
                "id": eid,
                "url": "https://www.hltv.org" + href,
                "name": name,
                "live": False,
                "start_ts": start_ts,
                "end_ts": end_ts,
                "location": loc,
                "country_code": cc,
                "logo_url": logo_url,
                "prize": prize,
            }
        )

    # 3. Small events in upcoming months
    months_holder = re.findall(
        r'<div class="events-month">([\s\S]*?)(?=<div class="events-month">|$)',
        html,
    )
    for mh in months_holder:
        for m in re.finditer(
            r'<a href="(/events/(\d+)/[^\"]+)"[^>]*class="[^\"]*\bsmall-event\b[^\"]*"[^>]*>([\s\S]*?)</a>',
            mh,
        ):
            href, eid, content = m.group(1), m.group(2), m.group(3)
            name_m = re.search(r'class="text-ellipsis">([^<]+)', content)
            name = _clean(name_m.group(1)) if name_m else ""
            dates = re.findall(r'data-unix="(\d+)"', content)
            start_ts = int(dates[0]) // 1000 if dates else 0
            end_ts = int(dates[1]) // 1000 if len(dates) > 1 else start_ts

            logo_m = re.search(r'<img[^>]+src="([^"]+)"', content)
            logo_url = unescape(logo_m.group(1)) if logo_m else ""

            loc, cc = _place_from(content)
            prize = _prize_from(content)

            events.append(
                {
                    "id": eid,
                    "url": "https://www.hltv.org" + href,
                    "name": name,
                    "live": False,
                    "start_ts": start_ts,
                    "end_ts": end_ts,
                    "location": loc,
                    "country_code": cc,
                    "logo_url": logo_url,
                    "prize": prize,
                }
            )

    # Deduplicate by event id. The ongoing card is listed first and often has
    # no place or prize; a later big/small card for the same id keeps those.
    seen: dict[str, dict] = {}
    unique: list[dict] = []
    for ev in events:
        prev = seen.get(ev["id"])
        if prev is None:
            seen[ev["id"]] = ev
            unique.append(ev)
            continue
        _merge_event(prev, ev)

    return unique


_TIER_KEYWORDS = {
    "T1": [
        "major", "pgl", "iem", "katowice", "cologne",
        "blast", "esl pro league", "epl", "world final",
    ],
    "T2": [
        "cct", "challenger league", "ecl", "res", "yalla",
        "compass", "thunderpick", "mesa", "fiesta", "nodwin", "starladder",
    ],
    "T3": [
        "closed qualifier", "open qualifier", "qualifier",
        "cash cup", "academy", "regional cup", "series qualifier", "esea",
    ],
}


def classify_event_tier(event_name: str, stars: int = 0) -> str:
    """Classify match/event into T1, T2, T3 or Other."""
    ev = (event_name or "").lower()
    if stars >= 4:
        return "T1"

    is_qualifier = bool(re.search(r"\b(qualifier|closed|open\s+qualifier)\b", ev))

    for kw in _TIER_KEYWORDS["T1"]:
        if kw in ev:
            if is_qualifier:
                return "T3"
            return "T1"

    if stars >= 2:
        return "T2"

    for kw in _TIER_KEYWORDS["T2"]:
        if kw in ev:
            if is_qualifier:
                return "T3"
            return "T2"

    for kw in _TIER_KEYWORDS["T3"]:
        if kw in ev:
            return "T3"

    if stars == 1:
        return "T3"

    return "Other"


def tier_rank(tier: str) -> int:
    return {"Major": 0, "T1": 1, "T2": 2, "T3": 3, "Other": 4}.get(tier, 5)


def tier_label(tier: str) -> str:
    return {
        "Major": "Major",
        "T1": "Tier 1",
        "T2": "Tier 2",
        "T3": "Tier 3",
        "Other": "Other",
    }.get(tier or "", tier or "Other")


def remain_text(hours: float) -> str:
    """Countdown copy. Over a day: 天 小时 分. A day or less: 小时 分."""
    if hours <= 0:
        return "还有 1 分"
    seconds = int(round(hours * 3600))
    if hours > 24:
        days, rem = divmod(seconds, 86400)
        hrs, rem = divmod(rem, 3600)
        mins = rem // 60
        parts: list[str] = []
        if days:
            parts.append(f"{days} 天")
        if hrs:
            parts.append(f"{hrs} 小时")
        if mins or not parts:
            parts.append(f"{mins} 分")
        return "还有 " + " ".join(parts)
    hrs, rem = divmod(seconds, 3600)
    mins = rem // 60
    if hrs and mins:
        return f"还有 {hrs} 小时 {mins} 分"
    if hrs:
        return f"还有 {hrs} 小时"
    return f"还有 {max(mins, 1)} 分"


def classify_tier(name: str, stars: int = 0) -> str:
    """Return 'Major', 'T1', 'T2', 'T3', or 'Other'."""
    lower = (name or "").lower()
    if "major" in lower:
        return "Major"
    return classify_event_tier(name, stars=stars)


def filter_and_sort_events(
    events: Sequence[dict],
    *,
    allowed_tiers: Sequence[str] = ("Major", "T1"),
    max_days: int | None = 92,
    now: datetime | None = None,
) -> list[dict]:
    """Filter events by tier and timeframe (default 3 months) and sort by live first then days left."""
    if now is None:
        now = datetime.now(CST)
    today = now.date()

    filtered: list[dict] = []
    for raw in events:
        ev = dict(raw)
        tier = classify_tier(ev.get("name") or "")
        if tier not in allowed_tiers:
            continue
        ev["tier"] = tier

        start_ts = ev.get("start_ts") or 0
        if start_ts:
            start_dt = datetime.fromtimestamp(start_ts, CST)
            ev["start_date"] = start_dt.date()
            ev["days_left"] = (start_dt.date() - today).days
        else:
            ev["start_date"] = None
            ev["days_left"] = 9999

        if max_days is not None and not ev.get("live"):
            days_left = ev["days_left"]
            if days_left > max_days:
                continue

        filtered.append(ev)

    # Sort: ongoing/live first (0 if live else 1), then days_left ascending, then start_ts
    filtered.sort(
        key=lambda x: (
            0 if x.get("live") else 1,
            x.get("days_left", 9999),
            x.get("start_ts", 0),
        )
    )
    return filtered


def format_events_html(events: Sequence[dict], *, limit: int = 15, now: datetime | None = None) -> str:
    """Format events list into Telegram HTML message."""
    if not events:
        return "暂无近期 Major / T1 赛事信息。"

    now = now or datetime.now(CST)
    lines = ["<b>近期赛事</b>", ""]
    for ev in events[:limit]:
        tier = ev.get("tier") or "T2"
        name = escape(ev.get("name") or "Unknown Event")
        date_range = format_event_date_range(
            ev.get("start_ts") or 0, ev.get("end_ts") or 0, pending="待定", now=now
        )
        start_ts = int(ev.get("start_ts") or 0)
        if ev.get("live"):
            status_str = "进行中"
        elif start_ts > 0:
            left = (datetime.fromtimestamp(start_ts, CST) - now).total_seconds() / 3600.0
            status_str = remain_text(left) if left > 0 else "进行中"
        else:
            days_left = int(ev.get("days_left") or 0)
            status_str = remain_text(days_left * 24) if days_left > 0 else "今天开赛"
        loc = (ev.get("location") or "").strip()
        flag = country_code_to_emoji(str(ev.get("country_code") or ""))
        place = " ".join(bit for bit in (flag, loc) if bit)
        prize = ev.get("prize")
        quote = ["<b>赛事</b>", f"<b>{escape(tier_label(tier))}</b>", f"<b>{name}</b>"]
        if place:
            quote.append(place)
        quote.append(date_range)
        quote.append(f"<b>{status_str}</b>")
        if prize and prize not in ("_", "TBA", "Other"):
            quote.append(prize)
        url = (ev.get("url") or "").strip()
        if url:
            quote.append(f'<a href="{escape(url)}">打开赛事</a>')
        lines.append("<blockquote>" + "\n".join(quote) + "</blockquote>")
    return "\n".join(lines).strip()


def fetch_events(timeout: float = 25.0) -> list[dict]:
    import time as _time

    now = _time.monotonic()
    if _EVENTS_CACHE["rows"] and now - _EVENTS_CACHE["at"] < EVENTS_CACHE_TTL:
        log.debug("events cache hit n=%s age=%.1fs", len(_EVENTS_CACHE["rows"]), now - _EVENTS_CACHE["at"])
        return list(_EVENTS_CACHE["rows"])

    _st, body, _ = request(EVENTS_URL, timeout=timeout)
    html_text = body.decode("utf-8", "replace")
    rows = keep_event_places(parse_events_list(html_text), fetch=True)

    # Enrich event logos with true icons from homepage sidebar if available
    try:
        _st_home, home_body, _ = request("https://www.hltv.org/", timeout=10.0)
        home_html = home_body.decode("utf-8", "replace")
        aside = re.search(r'<aside><h1><a href="/events"[^>]*>EVENTS</a></h1>([\s\S]*?)</aside>', home_html)
        if aside:
            for m in re.finditer(r'<a href="/events/(\d+)/[^"]*"[^>]*>([\s\S]*?)</a>', aside.group(1)):
                eid, content = m.group(1), m.group(2)
                img_m = re.search(r'<img[^>]+src="([^"]+)"', content)
                if img_m:
                    aside_logo = unescape(img_m.group(1))
                    for r in rows:
                        if r.get("id") == eid:
                            r["logo_small_url"] = aside_logo
                            if not r.get("logo_url"):
                                r["logo_url"] = aside_logo
    except Exception as e:
        log.debug("failed to enrich logos from homepage aside: %s", e)

    log.info("events fetched n=%s bytes=%s", len(rows), len(body))
    _EVENTS_CACHE["at"] = now
    _EVENTS_CACHE["rows"] = rows
    return list(rows)
