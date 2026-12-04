from hltv_bot.bot import DEFAULT_ADMIN_ID, HltvTelegramBot
from hltv_bot.http import CloudflareError, cf_hint, request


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


def test_chrome_challenge_html_raises(monkeypatch):
    monkeypatch.setattr(
        "hltv_bot.cdp.fetch_via_chrome",
        lambda url, timeout=25.0: (200, b"<title>Just a moment...</title>", {}),
    )
    monkeypatch.setattr("hltv_bot.http._HTML_GAP.sleep", lambda *a, **k: 0.0)
    monkeypatch.setattr("hltv_bot.http._reload_keeper_once", lambda: False)
    try:
        request("https://www.hltv.org/matches")
        assert False, "expected CloudflareError"
    except CloudflareError:
        pass


def test_challenge_recovered_by_keeper_reload(monkeypatch):
    replies = [(403, b"challenge", {"cf-mitigated": "challenge"}), (200, b"<html>ok</html>", {})]
    seen: list[str] = []

    def fake_chrome(url, timeout=25.0):
        seen.append(url)
        return replies.pop(0)

    reloads: list[int] = []
    monkeypatch.setattr("hltv_bot.cdp.fetch_via_chrome", fake_chrome)
    monkeypatch.setattr("hltv_bot.http._HTML_GAP.sleep", lambda *a, **k: 0.0)
    monkeypatch.setattr("hltv_bot.http.time.sleep", lambda *a, **k: None)
    monkeypatch.setattr("hltv_bot.http._reload_keeper_once", lambda: reloads.append(1) or True)
    st, body, _ = request("https://www.hltv.org/matches")
    assert st == 200 and body.startswith(b"<html>")
    assert reloads == [1]
    assert len(seen) == 2


def test_cf_hint_points_at_the_keeper_tab():
    text = cf_hint()
    assert "noVNC" in text
    assert "hltv-chrome" in text


def test_cf_alert_names_the_keeper_tab(monkeypatch):
    sent: list[str] = []

    class Tg:
        def send_message(self, chat_id, text):
            sent.append(text)
            return {"message_id": 1}

        def delete_message(self, chat_id, message_id):
            pass

    bot = HltvTelegramBot(Tg(), admin_ids={DEFAULT_ADMIN_ID}, cdp_url=None)
    bot._note_cf("matches", CloudflareError(403, "https://www.hltv.org/matches", "challenge"))
    assert sent
    assert "noVNC" in sent[0]
    assert "会话文件" not in sent[0]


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
