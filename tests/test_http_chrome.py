import time

import hltv_bot.http as http
from hltv_bot.bot import CF_FETCH_HOLD, DEFAULT_ADMIN_ID, HltvTelegramBot
from hltv_bot.http import CHALLENGE_RETRY_SLEEPS, CloudflareError, cf_hint, request
from hltv_bot.keeper import keeper_tab_challenged, note_keeper_health


def test_request_rejects_other_hosts():
    try:
        request("https://example.com/matches")
        assert False, "expected RuntimeError"
    except RuntimeError as e:
        assert "hltv.org" in str(e)


def test_request_rejects_post():
    try:
        request("https://www.hltv.org/matches", method="POST")
        assert False, "expected RuntimeError"
    except RuntimeError as e:
        assert "GET" in str(e)


def test_chrome_fetch(monkeypatch):
    called = {}

    def fake_chrome(url, timeout=25.0):
        called["url"] = url
        return 200, b"<html>ok</html>", {"content-type": "text/html"}

    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr("hltv_bot.http._HTML_GAP.sleep", lambda *a, **k: 0.0)
    st, body, _ = request("https://www.hltv.org/matches")
    assert st == 200
    assert body.startswith(b"<html>")
    assert called["url"] == "https://www.hltv.org/matches"


def _quiet_clock(monkeypatch):
    note_keeper_health(False)
    http._last_chrome_reload = 0.0
    gaps: list[float] = []
    sleeps: list[float] = []
    monkeypatch.setattr("hltv_bot.http._HTML_GAP.sleep", lambda *a, **k: gaps.append(1.0) or 0.0)
    monkeypatch.setattr("hltv_bot.http.time.sleep", lambda delay: sleeps.append(delay))
    return gaps, sleeps


def test_challenge_retries_stay_bounded():
    assert 2 <= len(CHALLENGE_RETRY_SLEEPS) <= 3
    total = sum(CHALLENGE_RETRY_SLEEPS)
    assert 10.0 <= total <= 20.0


def test_chrome_challenge_html_raises(monkeypatch):
    gaps, sleeps = _quiet_clock(monkeypatch)
    calls: list[int] = []

    def fake_chrome(url, timeout=25.0):
        calls.append(1)
        return 200, b"<title>Just a moment...</title>", {}

    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr(
        "hltv_bot.cdp.reload_keeper_page",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("reload")),
    )
    try:
        request("https://www.hltv.org/matches")
        assert False, "expected CloudflareError"
    except CloudflareError:
        pass
    assert len(calls) == 1 + len(CHALLENGE_RETRY_SLEEPS)
    assert sleeps == list(CHALLENGE_RETRY_SLEEPS)
    assert gaps == [1.0]


def test_transient_challenge_retries_without_reload_or_alert(monkeypatch):
    """A short-lived fetch 403 clears on retry. Do not reload or page an admin."""
    _quiet_clock(monkeypatch)
    replies = [
        (403, b"Just a moment", {"cf-mitigated": "challenge"}),
        (403, b"Just a moment", {"cf-mitigated": "challenge"}),
        (200, b"<html>ok</html>", {}),
    ]
    seen: list[str] = []

    def fake_chrome(url, timeout=25.0):
        seen.append(url)
        return replies.pop(0)

    reloads: list[int] = []
    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr("hltv_bot.cdp.reload_keeper_page", lambda *a, **k: reloads.append(1) or True)

    sent: list[str] = []

    class Tg:
        def send_message(self, chat_id, text):
            sent.append(text)
            return {"message_id": 1}

        def delete_message(self, chat_id, message_id):
            pass

    bot = HltvTelegramBot(Tg(), admin_ids={DEFAULT_ADMIN_ID}, cdp_url=None)
    st, body, _ = request("https://www.hltv.org/matches")
    assert st == 200 and body.startswith(b"<html>")
    assert reloads == []
    assert len(seen) == 3
    assert sent == []
    assert keeper_tab_challenged() is False
    bot._note_cf("matches", CloudflareError(403, "https://www.hltv.org/matches", "challenge"))
    assert sent == []


def test_429_does_not_retry_or_reload(monkeypatch):
    _quiet_clock(monkeypatch)
    calls: list[int] = []

    def fake_chrome(url, timeout=25.0):
        calls.append(1)
        return 429, b"slow down", {}

    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr(
        "hltv_bot.cdp.reload_keeper_page",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("reload")),
    )
    try:
        request("https://www.hltv.org/matches")
        assert False, "expected CloudflareError"
    except CloudflareError as e:
        assert e.status == 429
    assert calls == [1]


def test_real_challenge_reloads_after_retries_and_waits_for_load(monkeypatch):
    note_keeper_health(True)
    http._last_chrome_reload = 0.0
    monkeypatch.setattr("hltv_bot.http._HTML_GAP.sleep", lambda *a, **k: 0.0)
    monkeypatch.setattr("hltv_bot.http.time.sleep", lambda *a, **k: None)
    monkeypatch.setattr("hltv_bot.cdp.vnc_up", lambda: False)
    reloads: list[bool] = []
    fetches: list[int] = []

    def fake_chrome(url, timeout=25.0):
        fetches.append(1)
        if reloads:
            return 200, b"<html>ok</html>", {}
        return 403, b"Just a moment", {"cf-mitigated": "challenge"}

    def reload(*a, **k):
        reloads.append(True)
        return True

    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr("hltv_bot.cdp.reload_keeper_page", reload)
    st, body, _ = request("https://www.hltv.org/matches")
    assert st == 200 and body.startswith(b"<html>")
    assert reloads == [True]
    assert len(fetches) == 1 + len(CHALLENGE_RETRY_SLEEPS) + 1


def test_reload_that_does_not_finish_does_not_fetch_into_it(monkeypatch):
    note_keeper_health(True)
    http._last_chrome_reload = 0.0
    monkeypatch.setattr("hltv_bot.http._HTML_GAP.sleep", lambda *a, **k: 0.0)
    monkeypatch.setattr("hltv_bot.http.time.sleep", lambda *a, **k: None)
    monkeypatch.setattr("hltv_bot.cdp.vnc_up", lambda: False)
    fetches: list[int] = []

    def fake_chrome(url, timeout=25.0):
        fetches.append(1)
        return 403, b"Just a moment", {"cf-mitigated": "challenge"}

    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr("hltv_bot.cdp.reload_keeper_page", lambda *a, **k: False)
    try:
        request("https://www.hltv.org/matches")
        assert False, "expected CloudflareError"
    except CloudflareError:
        pass
    assert len(fetches) == 1 + len(CHALLENGE_RETRY_SLEEPS)


def test_challenge_reload_respects_gap_and_skips_vnc(monkeypatch):
    note_keeper_health(True)
    http._last_chrome_reload = 0.0
    monkeypatch.setattr("hltv_bot.http._HTML_GAP.sleep", lambda *a, **k: 0.0)
    monkeypatch.setattr("hltv_bot.http.time.sleep", lambda *a, **k: None)
    monkeypatch.setattr("hltv_bot.cdp.vnc_up", lambda: False)
    reloads: list[int] = []

    def fake_chrome(url, timeout=25.0):
        return 403, b"Just a moment", {"cf-mitigated": "challenge"}

    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr("hltv_bot.cdp.reload_keeper_page", lambda *a, **k: reloads.append(1) or True)
    try:
        request("https://www.hltv.org/matches")
        assert False, "expected CloudflareError"
    except CloudflareError:
        pass
    assert reloads == [1]
    try:
        request("https://www.hltv.org/matches")
        assert False, "expected CloudflareError"
    except CloudflareError:
        pass
    assert reloads == [1]
    monkeypatch.setattr("hltv_bot.cdp.vnc_up", lambda: True)
    http._last_chrome_reload = 0.0
    try:
        request("https://www.hltv.org/matches")
        assert False, "expected CloudflareError"
    except CloudflareError:
        pass
    assert reloads == [1]


def test_cf_hint_points_at_the_keeper_tab():
    text = cf_hint()
    assert "noVNC" in text
    assert "hltv-chrome" in text


def _tg_bot():
    sent: list[str] = []

    class Tg:
        def send_message(self, chat_id, text):
            sent.append(text)
            return {"message_id": 1}

        def delete_message(self, chat_id, message_id):
            pass

    bot = HltvTelegramBot(Tg(), admin_ids={DEFAULT_ADMIN_ID}, cdp_url=None)
    return bot, sent


def test_cf_alert_names_the_keeper_tab(monkeypatch):
    note_keeper_health(True)
    bot, sent = _tg_bot()
    err = CloudflareError(403, "https://www.hltv.org/matches", "challenge")
    bot._note_cf("matches", err)
    bot._note_cf("matches", err)
    assert len(sent) == 1
    assert "noVNC" in sent[0]
    assert "Turnstile" in sent[0]
    assert "会话文件" not in sent[0]


def test_healthy_tab_fetch_blip_does_not_alert():
    note_keeper_health(False)
    bot, sent = _tg_bot()
    err = CloudflareError(403, "https://www.hltv.org/matches", "challenge")
    bot._note_cf("matches", err)
    bot._cf_fetch_fail_since["matches"] = time.monotonic() - 30
    bot._note_cf("matches", err)
    assert sent == []
    assert bot.last_error.startswith("matches:")


def test_sustained_fetch_challenge_alerts_without_turnstile():
    note_keeper_health(False)
    bot, sent = _tg_bot()
    bot._cf_fetch_fail_since["matches"] = time.monotonic() - (CF_FETCH_HOLD + 1)
    bot._note_cf("matches", CloudflareError(403, "https://www.hltv.org/matches", "challenge"))
    assert len(sent) == 1
    assert "Turnstile" not in sent[0]
    assert "标签页被拦" not in sent[0]
    assert "fetch" in sent[0]
    bot._note_cf("matches", CloudflareError(403, "https://www.hltv.org/matches", "challenge"))
    assert len(sent) == 1


def test_successful_fetch_clears_the_blip(monkeypatch):
    bot, _sent = _tg_bot()
    bot._cf_fetch_fail_since["matches"] = time.monotonic()
    bot._cf_fetch_fail_since["events"] = time.monotonic()
    monkeypatch.setattr("hltv_bot.bot.fetch_matches", lambda fresh=True: [])
    bot._refresh_list()
    assert "matches" not in bot._cf_fetch_fail_since
    assert "events" in bot._cf_fetch_fail_since
    monkeypatch.setattr("hltv_bot.bot.fetch_events", lambda: [])
    bot._event_rows = None
    bot._events_next = 0.0
    bot._events_retry_at = 0.0
    bot._maybe_events()
    assert "events" not in bot._cf_fetch_fail_since


def test_status_lists_keeper(tmp_path):
    sent = []

    class Tg:
        def send_message(self, chat_id, text):
            sent.append(text)
            return {"message_id": 1}

        def delete_message(self, chat_id, message_id):
            pass

    bot = HltvTelegramBot(Tg(), admin_ids={DEFAULT_ADMIN_ID}, cdp_url=None)
    bot._cmd_status(DEFAULT_ADMIN_ID)
    blob = sent[0]
    assert "CST" in blob
    assert "无声" in blob
    assert "chrome" in blob
    assert "keeper cf" in blob
    assert "版本" in blob and "build" in blob
    assert "commit" in blob
    assert "会话文件" not in blob
