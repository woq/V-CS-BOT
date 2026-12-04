from hltv_bot.cards import _events_html, _match_html, _matches_html, render_card
from hltv_bot.skins import PGL_SINGAPORE, page_skin, skin_for_id


def _body(html: str) -> str:
    return html.split("</style>", 1)[-1]


def test_singapore_major_ids_hit_and_names_do_not():
    assert skin_for_id("8302") is PGL_SINGAPORE
    assert skin_for_id("9303") is PGL_SINGAPORE
    assert skin_for_id("9304") is PGL_SINGAPORE
    assert skin_for_id("8244") is None
    assert skin_for_id("") is None
    assert "8302" in PGL_SINGAPORE.event_ids


def test_score_card_uses_wine_page_by_id():
    card = {
        "view": "match",
        "kind": "score",
        "label": "比分",
        "team1": "TYLOO",
        "team2": "FaZe",
        "pair": ("9", "6"),
        "event": "Some Other Title",
        "event_id": "8302",
        "note": "当前图 · bo3",
    }
    assert page_skin(card) is PGL_SINGAPORE
    assert PGL_SINGAPORE.bg == (0x2A, 0x0C, 0x12)
    html = _match_html(card, 420, 520)
    assert "skin-on-pgl-singapore" in html
    assert "class='card skin-pgl-singapore'" in html
    body = _body(html)
    assert "skin-pgl-singapore" in body
    assert render_card(card).startswith(b"\x89PNG")

    stage = {**card, "event_id": "9304", "event": "PGL Major Singapore 2026 Stage 2"}
    assert page_skin(stage) is PGL_SINGAPORE
    assert "class='card skin-pgl-singapore'" in _match_html(stage, 420, 520)


def test_other_event_keeps_default_page():
    card = {
        "view": "match",
        "kind": "score",
        "team1": "Spirit",
        "team2": "G2",
        "pair": ("1", "0"),
        "event": "PGL Major Singapore 2026",
        "event_id": "8244",
    }
    assert page_skin(card) is None
    body = _body(_match_html(card, 420, 520))
    assert "class='card'" in body
    assert "skin-pgl-singapore" not in body


def test_mixed_list_skins_only_the_matching_row():
    card = {
        "view": "events",
        "rows": [
            {"id": "8302", "name": "PGL Major Singapore 2026", "tier": "Major", "location": "Singapore", "when": "12-02 – 12-13", "prize": "$1,250,000"},
            {"id": "8244", "name": "IEM Cologne 2026", "tier": "T1", "location": "Cologne", "when": "12-02 – 12-13", "prize": "$1,250,000"},
        ],
    }
    assert page_skin(card) is None
    body = _body(_events_html(card, 400, 416))
    assert "class='card'" in body
    assert "event-row skin-pgl-singapore" in body
    assert "Singapore" in body and "Cologne" in body
    assert "12-02" in body and "$1,250,000" in body
    assert body.count("skin-pgl-singapore") == 1
    assert "egrid" in body

    matches = {
        "view": "matches",
        "rows": [
            {"team1": "TYLOO", "team2": "FaZe", "event": "PGL Major Singapore 2026", "event_id": "8302", "time": "18:00"},
            {"team1": "Spirit", "team2": "G2", "event": "IEM Cologne 2026", "event_id": "77", "time": "21:00"},
        ],
    }
    assert page_skin(matches) is None
    listed = _body(_matches_html(matches, 600, 416))
    assert listed.count("mcard mbody skin-pgl-singapore") == 1
    assert "mcard mbody'" in listed
    assert "event-chip skin-pgl-singapore" in listed


def test_uniform_list_skins_the_page():
    card = {
        "view": "matches",
        "rows": [
            {"team1": "TYLOO", "team2": "FaZe", "event": "PGL Major Singapore 2026", "event_id": "8302", "time": "18:00"},
            {"team1": "MOUZ", "team2": "FUT", "event": "Stage 2", "event_id": "9304", "time": "21:00"},
        ],
    }
    assert page_skin(card) is PGL_SINGAPORE
    html = _matches_html(card, 400, 416)
    assert "class='card skin-pgl-singapore'" in html
    assert render_card(card).startswith(b"\x89PNG")


def test_skinned_event_cell_matches_neighbor_height():
    from PIL import Image
    import io

    card = {
        "view": "events",
        "rows": [
            {
                "id": "8302",
                "name": "PGL Major Singapore 2026",
                "tier": "Major",
                "location": "Singapore",
                "when": "12-02 – 12-13",
                "prize": "$1,250,000",
            },
            {
                "id": "8244",
                "name": "IEM Cologne 2026",
                "tier": "T1",
                "location": "Cologne",
                "when": "12-02 – 12-13",
                "prize": "$1,250,000",
            },
        ],
    }
    image = Image.open(io.BytesIO(render_card(card))).convert("RGB")
    bg = image.getpixel((2, 2))
    width, height = image.size
    mid = width // 2

    def block(x0, x1):
        runs = []
        start = None
        for y in range(height):
            hit = False
            for x in range(x0, x1, 3):
                pixel = image.getpixel((x, y))
                if max(abs(pixel[i] - bg[i]) for i in range(3)) > 18:
                    hit = True
                    break
            if hit and start is None:
                start = y
            elif not hit and start is not None:
                runs.append((start, y - 1))
                start = None
        if start is not None:
            runs.append((start, height - 1))
        assert runs
        return max(runs, key=lambda item: item[1] - item[0])

    left = block(16, mid - 12)
    right = block(mid + 12, width - 16)
    assert abs(left[0] - right[0]) <= 4
    assert abs(left[1] - right[1]) <= 4


def test_event_card_skins_by_its_id():
    card = {
        "view": "event",
        "id": "8302",
        "tier": "Major",
        "name": "PGL Major Singapore 2026",
        "location": "Singapore",
        "remain": "还有 6 天",
    }
    assert page_skin(card) is PGL_SINGAPORE
    from hltv_bot.cards import _event_html

    html = _event_html(card, 480, 420)
    assert "class='card skin-pgl-singapore'" in html
    assert "event-solo skin-pgl-singapore" in html
    assert "pgl-singapore-lion.png" in PGL_SINGAPORE.css
    assert "center / 36% auto no-repeat" in PGL_SINGAPORE.css
    assert "opacity: 0.12" in PGL_SINGAPORE.css
