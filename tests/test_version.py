from hltv_bot.bot import _fmt_uptime
from hltv_bot.version import build_stamp


def test_build_stamp_reads_pyproject_without_build_info(monkeypatch):
    monkeypatch.delenv("HLTV_BUILD_VERSION", raising=False)
    monkeypatch.delenv("HLTV_BUILD_COMMIT", raising=False)
    monkeypatch.delenv("HLTV_BUILD_AT", raising=False)
    import hltv_bot.version as ver

    monkeypatch.setattr(ver, "_generated_parts", lambda: ("", "", ""))
    stamp = build_stamp()
    assert stamp["version"] == "0.2.0"
    assert stamp["commit"] == "-"
    assert stamp["built_at"] == "-"


def test_build_stamp_prefers_env(monkeypatch):
    monkeypatch.setenv("HLTV_BUILD_VERSION", "1.2.3")
    monkeypatch.setenv("HLTV_BUILD_COMMIT", "deadbee")
    monkeypatch.setenv("HLTV_BUILD_AT", "2026-12-01 06:43 UTC")
    stamp = build_stamp()
    assert stamp == {"version": "1.2.3", "commit": "deadbee", "built_at": "2026-12-01 06:43 UTC"}


def test_build_stamp_uses_generated_file(monkeypatch):
    monkeypatch.delenv("HLTV_BUILD_VERSION", raising=False)
    import hltv_bot.version as ver

    monkeypatch.setattr(ver, "_generated_parts", lambda: ("0.2.0", "abc1234", "2026-12-01 06:43 UTC"))
    stamp = build_stamp()
    assert stamp["commit"] == "abc1234"
    assert stamp["built_at"] == "2026-12-01 06:43 UTC"


def test_fmt_uptime():
    assert _fmt_uptime(0) == "0m"
    assert _fmt_uptime(59) == "0m"
    assert _fmt_uptime(90) == "1m"
    assert _fmt_uptime(3600) == "1h 0m"
    assert _fmt_uptime(3661) == "1h 1m"
    assert _fmt_uptime(86400 + 3600) == "1d 1h"
