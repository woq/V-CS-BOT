"""Outbound delay policy. Run on every commit/push (see AGENTS.md)."""

from pathlib import Path

from hltv_bot.bot import (
    CMD_COOLDOWN,
    DEFAULT_CMD_COOLDOWN,
    GET_UPDATES_FAIL_SLEEP,
    MSG_TTL,
    TTL_SHORT,
    TTL_MEDIUM,
    TTL_LONG,
    MATCH_PAGE_MAX,
    MATCH_PAGE_MIN,
    TG_COMMANDS_GAP,
)
from hltv_bot.http import HTML_MIN_GAP
from hltv_bot.matches import MATCH_CACHE_TTL
from hltv_bot.keeper import ADMIN_CHALLENGE_EVERY, KEEPER_TICK_EVERY
from hltv_bot.telegram_api import TG_RETRY_AFTER_CAP, retry_after_seconds

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "hltv_bot"


def _src(name: str) -> str:
    return (PKG / name).read_text(encoding="utf-8")


def test_delay_floors():
    assert HTML_MIN_GAP == 1.0
    assert MATCH_CACHE_TTL >= 45.0
    assert MSG_TTL >= 30.0
    assert TTL_SHORT == 30.0
    assert TTL_MEDIUM == 300.0
    assert TTL_LONG == 900.0
    assert GET_UPDATES_FAIL_SLEEP >= 3.0
    assert TG_COMMANDS_GAP >= 0.3
    assert MATCH_PAGE_MIN == 1.0
    assert MATCH_PAGE_MAX == 1.5
    assert MATCH_PAGE_MAX > MATCH_PAGE_MIN
    bot_src = _src("bot.py")
    assert "fetch_matches(fresh=True)" in bot_src
    assert "fetch_match_board" not in bot_src
    assert TG_RETRY_AFTER_CAP >= 15.0
    assert CMD_COOLDOWN["/matches"] >= 8.0
    assert CMD_COOLDOWN["/events"] >= 8.0
    assert DEFAULT_CMD_COOLDOWN >= 1.2
    assert KEEPER_TICK_EVERY >= 60.0
    assert ADMIN_CHALLENGE_EVERY >= 300.0


def test_html_only_goes_through_gapped_request():
    http = _src("http.py")
    assert "_HTML_GAP.sleep(HTML_MIN_GAP)" in http
    matches = _src("matches.py")
    assert "from hltv_bot.http import request" in matches
    assert "curl_cffi" not in matches
    assert "urlopen" not in matches
    events = _src("events.py")
    assert "from hltv_bot.http import request" in events
    assert "curl_cffi" not in events
    assert "urlopen" not in events


def test_live_package_has_no_curl_cffi():
    for path in PKG.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "curl_cffi" not in text, path.name


def test_bot_edit_cmd_getupdates_and_setcommands_gaps():
    src = _src("bot.py")
    assert "time.sleep(GET_UPDATES_FAIL_SLEEP)" in src
    assert "self._cool.allow(key, interval)" in src
    assert "time.sleep(TG_COMMANDS_GAP)" in src
    assert "disable_notification" not in src
    assert "silent=silent" in src
    assert "random.uniform(MATCH_PAGE_MIN, MATCH_PAGE_MAX)" in src
    assert "choose_poll_wait" in src
    assert "EVENTS_CACHE_TTL" in src
    assert "_events_loaded" not in src


def test_telegram_429_uses_retry_after_on_call_and_getupdates():
    src = _src("telegram_api.py")
    assert src.count("retry_after_seconds(") >= 2
    assert "def get_updates" in src
    assert 'e.code == 429' in src
    assert "retry_429=False" in src
    assert "class TelegramRateLimit" in src
    body = '{"parameters":{"retry_after":9}}'
    assert retry_after_seconds(body) == 9.0
    assert retry_after_seconds("not-json") == 3.0
    assert retry_after_seconds('{"parameters":{"retry_after":99}}') == TG_RETRY_AFTER_CAP


def test_urlopen_only_telegram_or_cli_probe():
    hits = []
    for path in PKG.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "urlopen" in text:
            hits.append(path.name)
    assert set(hits) <= {"telegram_api.py", "cdp.py"}


def test_cdp_and_keeper_do_not_use_curl_cffi():
    assert "curl_cffi" not in _src("cdp.py")
    assert "curl_cffi" not in _src("keeper.py")
    assert 'origin="http://127.0.0.1:9222"' in _src("cdp.py")
    assert "def fetch_via_chrome" in _src("cdp.py")
    assert "awaitPromise" in _src("cdp.py")
    assert "def _via_chrome" in _src("http.py")
    assert "close_extra_pages" in _src("cdp.py")


def test_units_do_not_start_chrome_from_the_bot():
    assert not (ROOT / ".github/workflows/deploy.yml").exists()
    assert not (ROOT / "requirements.txt").exists()
    assert not (ROOT / "archive" / "curl").exists()
    chrome = (ROOT / "deploy/chrome-session/hltv-chrome.service").read_text(encoding="utf-8")
    assert "Restart=no" in chrome
    assert "Restart=always" not in chrome
    assert "--no-sandbox" in chrome
    bot_unit = (ROOT / "deploy/hltv-bot.service").read_text(encoding="utf-8")
    assert "Wants=hltv-chrome" not in bot_unit
    assert "Requires=hltv-chrome" not in bot_unit
