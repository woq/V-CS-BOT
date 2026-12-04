"""Per-event card skins. Match rules and CSS live here; see docs/event-skins.md.

A skin paints PNG cards only (/matches, /events, score and event reminders).
The /watch text digest has no CSS and stays on the default look.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EventSkin:
    slug: str
    title: str
    # HLTV event ids. Stages of one major share a skin. Names do not match.
    event_ids: frozenset[str]
    # Crop color. Must be the same RGB as the skinned page background.
    bg: tuple[int, int, int]
    css: str

    @property
    def css_class(self) -> str:
        return f"skin-{self.slug}"


# Flag red is #EF3340. The field is that hue, darkened to wine.
# Live edges use #C41F33. Gold is lion-city bright gold, not the default acid yellow.
_PGL_SINGAPORE_CSS = """
html.skin-on-pgl-singapore, html.skin-on-pgl-singapore body,
.card.skin-pgl-singapore { background: #2a0c12; color: #f4f1ea; }
.card.skin-pgl-singapore .match-island,
.card.skin-pgl-singapore .winner-matchup,
.card.skin-pgl-singapore .winner-hero,
.card.skin-pgl-singapore .mcard,
.card.skin-pgl-singapore .event-solo,
.card.skin-pgl-singapore .event-row,
.card.skin-pgl-singapore .event-chip {
  background: #0a0a0a;
  border: 1.5px solid #3d141c;
  border-top: 2px solid #f6d36a;
  box-shadow: none;
}
.card.skin-pgl-singapore .mcard .event-chip {
  background: transparent;
  border-color: rgba(246, 211, 106, 0.35);
}
.card.skin-pgl-singapore .match-island.is-live,
.card.skin-pgl-singapore .mcard[data-live="1"] {
  border-color: #c41f33;
  border-top-color: #f6d36a;
  box-shadow: 0 0 16px rgba(196, 31, 51, 0.35);
}
.mcard.skin-pgl-singapore,
.event-row.skin-pgl-singapore,
.event-solo.skin-pgl-singapore {
  background: #2a0c12;
  border: 1.5px solid #6e1a28;
  border-top: 2px solid #f6d36a;
  box-shadow: none;
}
.mcard.skin-pgl-singapore[data-live="1"] {
  border-color: #c41f33;
  border-top-color: #f6d36a;
}
.skin-pgl-singapore .event-chip {
  background: #0a0a0a;
  border: 1px solid #3d141c;
  border-top: 2px solid #f6d36a;
}
.card.skin-pgl-singapore .sheet-title {
  color: #f6d36a;
  border-bottom-color: rgba(246, 211, 106, 0.35);
}
.skin-pgl-singapore .kicker,
.skin-pgl-singapore .sheet-sub,
.skin-pgl-singapore .sc,
.skin-pgl-singapore .hero-score .num,
.skin-pgl-singapore .mmap-now,
.skin-pgl-singapore .mp.now,
.skin-pgl-singapore .mstars,
.skin-pgl-singapore .event-copy .name,
.skin-pgl-singapore .event-copy .remain {
  color: #f6d36a;
}
.skin-pgl-singapore .kicker { letter-spacing: 0.34em; font-weight: 700; }
.skin-pgl-singapore .event-copy .name { letter-spacing: 0.04em; }
.skin-pgl-singapore .event-chip .name { color: #f6d36a !important; }
.skin-pgl-singapore .name,
.skin-pgl-singapore .event-copy .place,
.skin-pgl-singapore .event-copy .when,
.skin-pgl-singapore .event-copy .prize,
.skin-pgl-singapore .event-copy .sub,
.skin-pgl-singapore .event-copy .foot,
.skin-pgl-singapore .foot,
.skin-pgl-singapore .note,
.skin-pgl-singapore .stamp,
.skin-pgl-singapore .mtime,
.skin-pgl-singapore .mmap-rest,
.skin-pgl-singapore .mmap-fmt,
.skin-pgl-singapore .mevent,
.skin-pgl-singapore .map-final-score,
.skin-pgl-singapore .opp,
.skin-pgl-singapore .event,
.skin-pgl-singapore .place,
.skin-pgl-singapore .when,
.skin-pgl-singapore .prize,
.skin-pgl-singapore .sub,
.skin-pgl-singapore .mp,
.skin-pgl-singapore .remain.final {
  color: #f4f1ea;
}
.skin-pgl-singapore .sc.soon,
.skin-pgl-singapore .hero-score .num.lose,
.skin-pgl-singapore .m-side.lose { color: #c8bfb4; }
.skin-pgl-singapore .hero-score .dash,
.skin-pgl-singapore .m-sep { color: #6e6258; }
.skin-pgl-singapore .mp { background: #141414; }
.skin-pgl-singapore .mp.now { background: rgba(246, 211, 106, 0.12); }
.skin-pgl-singapore .winner-badge,
.skin-pgl-singapore .badge-ht,
.skin-pgl-singapore .mcovered {
  color: #0a0a0a;
  background: #f6d36a;
}
.skin-pgl-singapore .mtag.on {
  color: #f4f1ea;
  background: #c41f33;
}
.skin-pgl-singapore .mfmt {
  color: #f6d36a;
  background: rgba(246, 211, 106, 0.1);
  border-color: rgba(246, 211, 106, 0.4);
}
.skin-pgl-singapore .tier.tier-major {
  color: #f6d36a;
  border-bottom-color: #f6d36a;
}
.card.skin-pgl-singapore .match-island,
.card.skin-pgl-singapore .winner-matchup,
.card.skin-pgl-singapore .event-solo,
.card.skin-pgl-singapore .mcard,
.event-row.skin-pgl-singapore,
.event-solo.skin-pgl-singapore,
.mcard.skin-pgl-singapore {
  position: relative;
  overflow: hidden;
}
.card.skin-pgl-singapore .match-island::before,
.card.skin-pgl-singapore .winner-matchup::before,
.event-solo.skin-pgl-singapore::before,
.event-row.skin-pgl-singapore::before,
.mcard.skin-pgl-singapore::before {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
  background: url("__LION__") center / 36% auto no-repeat;
  opacity: 0.12;
  z-index: 0;
}
.card.skin-pgl-singapore .match-island > *,
.card.skin-pgl-singapore .winner-matchup > *,
.event-solo.skin-pgl-singapore > *,
.event-row.skin-pgl-singapore > *,
.mcard.skin-pgl-singapore > * {
  position: relative;
  z-index: 1;
}
"""

# Lion only, cropped from the Liquipedia lightmode lockup and painted white.
# The card draws it centered at 0.12. The red mark disappeared on the wine field.
_LION_URI = (Path(__file__).resolve().parent / "assets" / "pgl-singapore-lion.png").as_uri()

PGL_SINGAPORE = EventSkin(
    slug="pgl-singapore",
    title="PGL Major Singapore 2026",
    # 8302 is the main event. 9303 / 9304 are Stage 1 and Stage 2.
    event_ids=frozenset({"8302", "9303", "9304"}),
    bg=(0x2A, 0x0C, 0x12),
    css=_PGL_SINGAPORE_CSS.replace("__LION__", _LION_URI),
)

# First match wins. Put the more specific skin above a broader one.
SKINS: tuple[EventSkin, ...] = (PGL_SINGAPORE,)


def skin_for_id(event_id: str) -> EventSkin | None:
    eid = str(event_id or "").strip()
    if not eid:
        return None
    for skin in SKINS:
        if eid in skin.event_ids:
            return skin
    return None


def skin_class(event_id: str) -> str:
    skin = skin_for_id(event_id)
    if skin is None:
        return ""
    return " " + skin.css_class


def _uniform(event_ids: list[str]) -> EventSkin | None:
    """One skin for the page only when every row is that skin."""
    found: EventSkin | None = None
    if not event_ids:
        return None
    for event_id in event_ids:
        skin = skin_for_id(event_id)
        if skin is None:
            return None
        if found is None:
            found = skin
        elif found.slug != skin.slug:
            return None
    return found


def page_skin(card: dict) -> EventSkin | None:
    """Skin for the whole PNG page. Mixed events keep the default page."""
    view = (card or {}).get("view") or "match"
    if view == "guide":
        return None
    if view == "event":
        return skin_for_id(str(card.get("id") or ""))
    if view == "matches":
        rows = list(card.get("rows") or [])
        return _uniform([str(row.get("event_id") or "") for row in rows])
    if view == "events":
        rows = list(card.get("rows") or [])
        return _uniform([str(row.get("id") or "") for row in rows])
    return skin_for_id(str(card.get("event_id") or ""))
