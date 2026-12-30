import threading
import time

from hltv_bot.bot import DEFAULT_ADMIN_ID, HltvTelegramBot
from hltv_bot.cdp import CdpSnapshot, CdpUnavailable
from datetime import datetime

from hltv_bot.keeper import (
    ADMIN_CHALLENGE_EVERY,
    KEEPER_HEALTH_MAX_AGE,
    keeper_tab_challenged,
    note_keeper_health,
    reload_slot,
    tick_keeper,
)
from hltv_bot.matches import CST


class FakeTg:
    def __init__(self):
        self.sent = []
        self.photos = []
        self.deleted = []

    def send_message(self, chat_id, text):
        self.sent.append((chat_id, text, "msg"))
        return {"message_id": 10 + len(self.sent)}

    def send_photo(self, chat_id, photo_bytes, caption="", filename="cf-challenge.png"):
        self.photos.append((chat_id, photo_bytes, caption, filename))
        return {"message_id": 900 + len(self.photos)}

    def delete_message(self, chat_id, message_id):
        self.deleted.append(message_id)


def _bot(tmp_path):
    tg = FakeTg()
    bot = HltvTelegramBot(tg, admin_ids={DEFAULT_ADMIN_ID}, cdp_url="http://127.0.0.1:9222")
    return bot, tg


def test_challenge_alerts_photo_not_deleted(tmp_path, monkeypatch):
    bot, tg = _bot(tmp_path)
    snap = CdpSnapshot(
        title="Just a moment...",
        url="https://www.hltv.org/matches",
        cookies=[{"name": "__cf_bm", "value": "x", "domain": ".hltv.org"}],
        screenshot_png=b"png",
    )
    monkeypatch.setattr("hltv_bot.keeper.fetch_keeper_snapshot", lambda *a, **k: snap)
    tick_keeper(bot, sleep=lambda s: None)
    assert tg.photos
    assert all(mid < 900 or mid not in tg.deleted for mid in [900, 901])
    photo_ids = [900 + i for i in range(len(tg.photos))]
    assert not (set(photo_ids) & set(tg.deleted))
    assert bot.keeper_clearance is False
    assert keeper_tab_challenged() is True
    assert "challenge" in tg.sent[0][1].lower() or "challenge" in tg.photos[0][2].lower()


def test_cdp_down_does_not_raise(tmp_path, monkeypatch):
    bot, tg = _bot(tmp_path)

    def boom(*a, **k):
        raise CdpUnavailable("refused")

    monkeypatch.setattr("hltv_bot.keeper.fetch_keeper_snapshot", boom)
    from hltv_bot.keeper import _loop

    bot.tick_every = 60
    bot._keeper_stop = threading.Event()

    def stop_soon(*a, **k):
        bot._keeper_stop.set()
        return True

    monkeypatch.setattr(bot._keeper_stop, "wait", stop_soon)
    _loop(bot)
    assert bot.keeper_cdp == "down"
    assert keeper_tab_challenged() is None
    assert any("cdp down" in t[1] for t in tg.sent)


def test_healthy_tick_restores_clearance(tmp_path, monkeypatch):
    bot, tg = _bot(tmp_path)
    bot._was_challenge = True
    snap = CdpSnapshot(
        title="Matches",
        url="https://www.hltv.org/matches",
        cookies=[
            {"name": "cf_clearance", "value": "newcf", "domain": ".hltv.org", "expires": -1},
            {"name": "__cf_bm", "value": "newbm", "domain": ".hltv.org", "expires": -1},
        ],
        screenshot_png=None,
    )
    monkeypatch.setattr("hltv_bot.keeper.fetch_keeper_snapshot", lambda *a, **k: snap)
    monkeypatch.setattr("hltv_bot.keeper.close_extra_pages", lambda *a, **k: None)
    monkeypatch.setattr("hltv_bot.keeper.reload_keeper_page", lambda *a, **k: (_ for _ in ()).throw(AssertionError("reload")))
    tick_keeper(bot, sleep=lambda s: None)
    assert bot.keeper_clearance is True
    assert bot.keeper_challenge is False
    assert keeper_tab_challenged() is False
    assert any("restored" in t[1] for t in tg.sent)


def test_challenge_interval_constant():
    assert ADMIN_CHALLENGE_EVERY >= 300


def test_keeper_health_expires(monkeypatch):
    note_keeper_health(False)
    assert keeper_tab_challenged() is False
    started = time.monotonic()
    monkeypatch.setattr("hltv_bot.keeper.time.monotonic", lambda: started + KEEPER_HEALTH_MAX_AGE + 5)
    assert keeper_tab_challenged() is None
    note_keeper_health(None)


def test_reload_anchors_follow_the_list():
    noon = datetime(2026, 12, 1, 12, 0, tzinfo=CST)
    evening = datetime(2026, 12, 1, 17, 0, tzinfo=CST)
    night = datetime(2026, 12, 1, 2, 0, tzinfo=CST)
    assert reload_slot(noon, has_matches=False) == "2026-12-01 09:50"
    assert reload_slot(evening, has_matches=False) == "2026-12-01 09:50"
    assert reload_slot(noon, has_matches=True) == "2026-12-01 09:50"
    assert reload_slot(evening, has_matches=True) == "2026-12-01 16:00"
    assert reload_slot(night, has_matches=True) == "2026-12-01 01:00"
    assert reload_slot(night, has_matches=False) == "2026-11-30 09:50"


def _healthy(monkeypatch, bot):
    snap = CdpSnapshot(
        title="Matches",
        url="https://www.hltv.org/matches",
        cookies=[{"name": "cf_clearance", "value": "newcf", "domain": ".hltv.org", "expires": -1}],
        screenshot_png=None,
    )
    monkeypatch.setattr("hltv_bot.keeper.fetch_keeper_snapshot", lambda *a, **k: snap)
    monkeypatch.setattr("hltv_bot.keeper.close_extra_pages", lambda *a, **k: None)
    return snap


def test_stale_matches_page_reloads(tmp_path, monkeypatch):
    bot, tg = _bot(tmp_path)
    _healthy(monkeypatch, bot)
    seen: list[str] = []
    bot._list_rows = [{"id": "1", "live": "0"}]
    bot._keeper_reload_slot = "2026-12-01 09:50"
    monkeypatch.setattr(
        "hltv_bot.keeper._clock",
        lambda: datetime(2026, 12, 1, 17, 0, tzinfo=CST),
    )
    monkeypatch.setattr("hltv_bot.keeper.reload_keeper_page", lambda url: seen.append(url))
    tick_keeper(bot, sleep=lambda s: None)
    assert seen == ["http://127.0.0.1:9222"]
    assert bot._keeper_reload_slot == "2026-12-01 16:00"
    assert tg.sent == []


def test_first_slot_does_not_reload(tmp_path, monkeypatch):
    bot, _tg = _bot(tmp_path)
    _healthy(monkeypatch, bot)
    monkeypatch.setattr(
        "hltv_bot.keeper._clock",
        lambda: datetime(2026, 12, 1, 17, 0, tzinfo=CST),
    )
    monkeypatch.setattr(
        "hltv_bot.keeper.reload_keeper_page",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("reload")),
    )
    tick_keeper(bot, sleep=lambda s: None)
    assert bot._keeper_reload_slot == "2026-12-01 09:50"


def test_live_match_postpones_reload(tmp_path, monkeypatch):
    bot, _tg = _bot(tmp_path)
    _healthy(monkeypatch, bot)
    bot._list_rows = [{"id": "1", "live": "1"}]
    bot._keeper_reload_slot = "2026-12-01 09:50"
    monkeypatch.setattr(
        "hltv_bot.keeper._clock",
        lambda: datetime(2026, 12, 1, 16, 10, tzinfo=CST),
    )
    monkeypatch.setattr(
        "hltv_bot.keeper.reload_keeper_page",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("reload")),
    )
    tick_keeper(bot, sleep=lambda s: None)
    assert bot._keeper_reload_slot == "2026-12-01 09:50"


def test_page_reloads_even_with_vnc_on(tmp_path, monkeypatch):
    bot, _tg = _bot(tmp_path)
    _healthy(monkeypatch, bot)
    monkeypatch.setattr("hltv_bot.cdp.vnc_up", lambda: True)
    bot._list_rows = [{"id": "1", "live": "0"}]
    bot._keeper_reload_slot = "2026-12-01 09:50"
    monkeypatch.setattr(
        "hltv_bot.keeper._clock",
        lambda: datetime(2026, 12, 1, 17, 0, tzinfo=CST),
    )
    seen: list[str] = []
    monkeypatch.setattr("hltv_bot.keeper.reload_keeper_page", lambda url: seen.append(url))
    tick_keeper(bot, sleep=lambda s: None)
    assert seen == ["http://127.0.0.1:9222"]
    assert bot._keeper_reload_slot == "2026-12-01 16:00"
