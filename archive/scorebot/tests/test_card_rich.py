from archive.scorebot.cardfmt import (
    format_connecting_html,
    format_rich_html,
    format_watch_debug_html,
)
from test_cardfmt import SNAP


def test_scoreboard_is_hltv_widget_tables():
    from test_cardfmt import SNAP

    rich = format_rich_html(SNAP)
    assert rich.count("<table") >= 2
    assert "<mark>CT</mark>" in rich
    assert "<b>T</b>" in rich
    assert "<aside>" not in rich
    assert "<h3>" not in rich
    assert "<ul>" not in rich
    assert "<mark>" in format_rich_html({**SNAP, "link": "disconnected"})
    assert "<caption>" in rich
    assert "compact" in rich


def test_connecting_has_no_fake_scoreboard():
    html = format_connecting_html(team1="G2", team2="Spirit", list_id="2396932")
    assert "G2" in html and "Spirit" in html
    assert "connecting" in html
    assert "0-0" not in html
    assert "<h3>" not in html
    assert html.rfind("connecting") > html.find("</table>")


def test_debug_watch_card_has_no_article_chrome():
    html = format_watch_debug_html(
        team1="G2",
        team2="Spirit",
        list_id="1",
        link="disconnected",
        lines=["ws connect failed"],
    )
    assert "<h3>" not in html
    assert "<ul>" not in html
    assert "<footer>" not in html
    assert "<pre>" in html
