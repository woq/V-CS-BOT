from __future__ import annotations

import re
from html import escape

from hltv_bot.events import classify_tier, tier_label
from hltv_bot.matches import both_sides_open, map_order, stage_label


def h(text: object) -> str:
    return escape(str(text), quote=False)


_RICH_BLOCK_RE = re.compile(
    r"</?(h[1-6]|p|ul|ol|li|table|tr|td|th|hr|footer|details|blockquote|"
    r"pre|figure|tg-button-row|tg-button)\b",
    re.I,
)


def plain_to_rich(text: str) -> str:
    """Turn a notice (plain or classic HTML) into a rich-html document.

    Block-tagged HTML is returned as-is. Otherwise blank lines split
    paragraphs and single newlines become <br>.
    """
    s = (text or "").strip()
    if not s:
        return "<p></p>"
    if _RICH_BLOCK_RE.search(s):
        return s
    chunks = re.split(r"\n\s*\n", s)
    parts: list[str] = []
    for chunk in chunks:
        chunk = chunk.strip("\n")
        if not chunk.strip():
            continue
        parts.append("<p>" + chunk.replace("\n", "<br>") + "</p>")
    return "".join(parts) or "<p></p>"


def format_kv_table(title: str, rows: list[tuple[str, str]]) -> str:
    lines = [f"<b>{h(title)}</b>\n"] if title else []
    for k, v in rows:
        if k is not None:
            lines.append(f"• <b>{h(k)}</b>: {v}")
    return "\n".join(lines)


def format_match_list(
    rows: list[dict],
    *,
    limit: int = 24,
    starred_only: bool = True,
) -> str:
    def star_n(r: dict) -> int:
        try:
            return int(r.get("stars") or 0)
        except (TypeError, ValueError):
            return 0

    rows = [r for r in rows if not both_sides_open(r)]
    if starred_only:
        rows = [r for r in rows if star_n(r) > 0]
    rows = rows[:limit]
    if not rows:
        if starred_only:
            return "没有 1 星及以上的比赛。"
        return "今天没有抓到比赛。"

    grouped: dict[str, list[dict]] = {}
    for r in rows:
        key = (r.get("event") or "").strip() or "其它"
        grouped.setdefault(key, []).append(r)

    def event_key(item: tuple[str, list[dict]]) -> tuple:
        name, ms = item
        stars = [star_n(x) for x in ms]
        live_n = sum(1 for x in ms if x.get("live") == "1")
        return (-max(stars, default=0), -live_n, name.lower())

    def match_key(r: dict) -> tuple:
        live = 0 if r.get("live") == "1" else 1
        t1 = (r.get("team1") or "").strip().upper()
        t2 = (r.get("team2") or "").strip().upper()
        has_tbd = 1 if (not t1 or not t2 or t1 in ("?", "TBD") or t2 in ("?", "TBD")) else 0
        return (live, has_tbd, -star_n(r))

    blocks: list[str] = []
    for event, matches in sorted(grouped.items(), key=event_key):
        matches = sorted(matches, key=match_key)
        lines = [
            f"<b>{h(tier_label(classify_tier(event)))}</b>",
            f"<b>{h(event)}</b>",
        ]
        for r in matches:
            n = star_n(r)
            live = r.get("live") == "1"
            clock = h(r.get("time") or ("LIVE" if live else ""))
            mark = "🔴" if live else "·"
            t1 = h(r.get("team1") or r.get("title") or "?")
            t2 = h(r.get("team2") or "")
            sc1 = (r.get("score1") or "").strip()
            sc2 = (r.get("score2") or "").strip()
            if sc1 or sc2:
                face = f"<b>{t1}</b>\n<code>{h(sc1 or '0')}</code>  –  <code>{h(sc2 or '0')}</code>\n<b>{t2}</b>"
            elif t2:
                face = f"<b>{t1}</b>\nvs\n<b>{t2}</b>"
            else:
                face = f"<b>{t1}</b>"
            current, rest = map_order(r)
            fmt = (r.get("format") or "").strip().lower()
            map_bits = []
            if current:
                map_bits.append(f"<b>{h(current)}</b>")
            map_bits.extend(h(name) for name in rest)
            if fmt:
                map_bits.append(h(fmt))
            stage_text = stage_label(r.get("stage"))
            if stage_text:
                map_bits.append(f"<b>{h(stage_text)}</b>")
            if map_bits:
                face += "\n" + " · ".join(map_bits)
            url = (r.get("url") or "").strip()
            star_s = "⭐" * n if n else ""
            head = f"{mark}  <code>{clock}</code>" if clock else mark
            foot = []
            if star_s:
                foot.append(star_s)
            mid = (r.get("id") or "").strip()
            if mid:
                foot.append(f"<code>{h(mid)}</code>")
            if url:
                foot.append(f'<a href="{h(url)}">打开</a>')
            lines.append("<blockquote>" + head + "\n" + face + "\n" + "  ".join(foot) + "</blockquote>")
        blocks.append("\n".join(lines))
    hint = (
        "<i>时间 CST · 至少 1 星</i>"
        if starred_only
        else "<i>时间 CST · /matches 只看有星赛事</i>"
    )
    blocks.append(hint)
    return "\n\n".join(blocks) + "\n"


def format_match_list_rich(
    rows: list[dict],
    *,
    limit: int = 24,
    starred_only: bool = True,
) -> str:
    def star_n(r: dict) -> int:
        try:
            return int(r.get("stars") or 0)
        except (TypeError, ValueError):
            return 0

    rows = list(rows)
    if starred_only:
        rows = [r for r in rows if star_n(r) > 0]
    rows = rows[:limit]
    if not rows:
        if starred_only:
            return (
                "<h3>Matches</h3>"
                "<p>没有带星级的比赛。</p>"
                "<p>发 <code>/matches all</code> 查看全部。</p>"
            )
        return "<h3>Matches</h3><p>今天没有抓到比赛。</p>"

    grouped: dict[str, list[dict]] = {}
    for r in rows:
        key = (r.get("event") or "").strip() or "其它"
        grouped.setdefault(key, []).append(r)

    def event_key(item: tuple[str, list[dict]]) -> tuple:
        name, ms = item
        stars = [star_n(x) for x in ms]
        live_n = sum(1 for x in ms if x.get("live") == "1")
        return (-max(stars, default=0), -live_n, name.lower())

    def match_key(r: dict) -> tuple:
        live = 0 if r.get("live") == "1" else 1
        t1 = (r.get("team1") or "").strip().upper()
        t2 = (r.get("team2") or "").strip().upper()
        has_tbd = 1 if (not t1 or not t2 or t1 in ("?", "TBD") or t2 in ("?", "TBD")) else 0
        return (live, has_tbd, -star_n(r))

    parts = ["<h3>Matches</h3>"]
    for event, matches in sorted(grouped.items(), key=event_key):
        matches = sorted(matches, key=match_key)
        rows_html = [
            "<tr>"
            "<th></th>"
            "<th>Match</th>"
            "<th align=\"right\">Time</th>"
            "</tr>"
        ]
        for r in matches:
            live = r.get("live") == "1"
            clock = r.get("time") or ("LIVE" if live else "")
            t1 = h(r.get("team1") or r.get("title") or "?")
            t2 = h(r.get("team2") or "")
            vs = f"<b>{t1}</b> – {t2}" if t2 else f"<b>{t1}</b>"
            stage_text = stage_label(r.get("stage"))
            if stage_text:
                vs += f" · <b>{h(stage_text)}</b>"
            n = star_n(r)
            stars = "⭐" * n if n else ""
            status = "<mark>LIVE</mark>" if live else stars
            time_cell = h(clock) if clock and not live else (stars if live and stars else "")
            url = (r.get("url") or "").strip()
            link = f'<br><a href="{h(url)}">详情</a>' if url else ""
            rows_html.append(
                "<tr>"
                f"<td>{status}</td>"
                f"<td>{vs}{link}</td>"
                f"<td align=\"right\"><code>{time_cell}</code></td>"
                "</tr>"
            )
        parts.append(f"<h4>{h(tier_label(classify_tier(event)))}</h4>")
        parts.append(f"<h4>{h(event)}</h4>")
        parts.append(
            '<table bordered striped compact>'
            + "".join(rows_html)
            + "</table>"
        )
    hint = (
        "时间 CST · 至少 1 星"
        if starred_only
        else "时间 CST · /matches 只看有星赛事"
    )
    parts.append(f"<footer>{h(hint)}</footer>")
    return "".join(parts)
