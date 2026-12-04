import time
from pathlib import Path

from hltv_bot import team_logos

def _real_png(size=(50, 50)) -> bytes:
    """A decodable PNG. Fake headers are rejected by the integrity check on purpose."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", size, (30, 90, 200, 255)).save(buf, format="PNG")
    return buf.getvalue()




def test_team_logo_is_cached_by_team_id(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(team_logos, "CACHE_DIR", tmp_path)
    png = _real_png()
    calls: list[str] = []

    def fake_download(urls):
        calls.extend(urls)
        return {urls[0]: png}

    monkeypatch.setattr(team_logos, "download_images", fake_download)
    first = team_logos.team_logo_uri("12895", "https://img-cdn.hltv.org/teamlogo/a.png?w=50")
    assert first.startswith("data:image/png")
    assert (tmp_path / "12895.png").is_file()

    # Same URL again: served from disk, no second fetch.
    again = team_logos.team_logo_uri("12895", "https://img-cdn.hltv.org/teamlogo/a.png?w=50")
    assert again == first
    assert calls == ["https://img-cdn.hltv.org/teamlogo/a.png?w=50"]


def test_new_logo_url_replaces_stale_artwork(monkeypatch, tmp_path: Path):
    """MIBR went day-only -> night-only; the old near-invisible art stuck for 30 days."""
    monkeypatch.setattr(team_logos, "CACHE_DIR", tmp_path)
    day = _real_png()
    night = _real_png((64, 64))
    calls: list[str] = []

    def fake_download(urls):
        calls.extend(urls)
        return {urls[0]: day if "day" in urls[0] else night}

    monkeypatch.setattr(team_logos, "download_images", fake_download)
    day_uri = team_logos.team_logo_uri("9215", "https://img-cdn.hltv.org/teamlogo/mibr-day.png?w=50")
    night_uri = team_logos.team_logo_uri("9215", "https://img-cdn.hltv.org/teamlogo/mibr-night.png?w=50")
    assert calls == [
        "https://img-cdn.hltv.org/teamlogo/mibr-day.png?w=50",
        "https://img-cdn.hltv.org/teamlogo/mibr-night.png?w=50",
    ]
    assert night_uri != day_uri
    assert night_uri == "data:image/png;base64," + __import__("base64").b64encode(night).decode()


def test_logo_cache_key_ignores_query():
    a = team_logos.logo_cache_key("https://img-cdn.hltv.org/teamlogo/g2.svg?w=50")
    b = team_logos.logo_cache_key("https://img-cdn.hltv.org/teamlogo/g2.svg?w=100")
    assert a == b
    assert a != team_logos.logo_cache_key("https://img-cdn.hltv.org/teamlogo/navi.svg")


def test_ensure_caches_and_prune_drops_stale(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(team_logos, "CACHE_DIR", tmp_path)
    png = _real_png()
    monkeypatch.setattr(team_logos, "_download_many", lambda urls: {urls[0]: png})

    url = "https://img-cdn.hltv.org/teamlogo/g2.svg"
    team_logos.ensure_team_logos([url, url])
    path = tmp_path / f"{team_logos.logo_cache_key(url)}.png"
    assert path.is_file()
    uri = team_logos.cached_data_uri(url)
    assert uri.startswith("data:image/png;base64,")

    stale = tmp_path / "old.png"
    stale.write_bytes(png)
    old = time.time() - team_logos.MAX_AGE_SEC - 10
    import os

    os.utime(stale, (old, old))
    assert team_logos.prune_team_logos() == 1
    assert not stale.exists()
    assert path.is_file()


def test_team_event_and_flag_retention(monkeypatch, tmp_path: Path):
    from hltv_bot import events as events_mod

    team_dir = tmp_path / "teams"
    event_dir = tmp_path / "events"
    flag_dir = tmp_path / "flags"
    team_dir.mkdir()
    event_dir.mkdir()
    flag_dir.mkdir()
    monkeypatch.setattr(team_logos, "CACHE_DIR", team_dir)
    monkeypatch.setattr(events_mod, "_LOGO_CACHE_DIR", event_dir)
    monkeypatch.setattr(events_mod, "_FLAGS_CACHE_DIR", flag_dir)
    png = _real_png()
    team = team_dir / "team.png"
    event = event_dir / "8057.png"
    flag = flag_dir / "PL.gif"
    for path in (team, event, flag):
        path.write_bytes(png if path.suffix == ".png" else b"GIF89a" + b"\x00" * 48)
    eight_days = time.time() - 8 * 24 * 3600
    import os

    for path in (team, event, flag):
        os.utime(path, (eight_days, eight_days))

    assert team_logos.prune_team_logos() == 0
    events_mod.ensure_event_logos([])
    events_mod.ensure_flags([])
    assert team.is_file()
    assert event.is_file()
    assert flag.is_file()


def test_html_body_is_dropped(monkeypatch):
    html = b"<html><body>nope</body></html>" + b"x" * 40
    png = _real_png()
    seen: list[str] = []

    def chrome(urls, timeout=20.0):
        seen.extend(urls)
        return {
            "https://img-cdn.hltv.org/teamlogo/a.svg": png,
            "https://img-cdn.hltv.org/teamlogo/b.svg": html,
        }

    monkeypatch.setattr(team_logos, "_chrome_batch", chrome)
    out = team_logos.download_images(
        ["https://img-cdn.hltv.org/teamlogo/a.svg", "https://img-cdn.hltv.org/teamlogo/b.svg"]
    )
    assert set(seen) == {
        "https://img-cdn.hltv.org/teamlogo/a.svg",
        "https://img-cdn.hltv.org/teamlogo/b.svg",
    }
    assert out["https://img-cdn.hltv.org/teamlogo/a.svg"].startswith(b"\x89PNG")
    assert "https://img-cdn.hltv.org/teamlogo/b.svg" not in out


def test_download_images_keeps_every_url(monkeypatch):
    png = _real_png()
    monkeypatch.setattr(team_logos, "_chrome_batch", lambda urls, timeout=20.0: {u: png for u in urls})
    urls = [f"https://img-cdn.hltv.org/teamlogo/{i}.png" for i in range(45)]
    out = team_logos.download_images(urls)
    assert set(out) == set(urls)


def test_sniff_rejects_html():
    assert team_logos._sniff(b"<html><body>nope</body></html>" + b"x" * 40) is None
    assert team_logos._sniff(b"<?xml version='1.0'?><svg xmlns='http://www.w3.org/2000/svg'></svg>") == "svg"


def _img(fmt: str, size=(8, 8)) -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", size, (200, 20, 20, 255)).save(buf, format=fmt)
    return buf.getvalue()


def test_sniff_recognises_avif():
    data = _img("AVIF")
    assert data[4:8] == b"ftyp"
    assert team_logos._sniff(data) == "avif"


def test_avif_logo_becomes_png():
    """img-cdn answers image/avif with AVIF, which WeasyPrint cannot paint."""
    data = _img("AVIF", (50, 50))
    assert team_logos._sniff(data) == "avif"
    out = team_logos._as_image(data)
    assert out is not None
    assert out.startswith(b"\x89PNG\r\n\x1a\n")


def test_webp_logo_becomes_png():
    data = _img("WEBP", (50, 50))
    out = team_logos._as_image(data)
    assert out is not None and out.startswith(b"\x89PNG")


def test_download_images_converts_avif(monkeypatch):
    """End of the real path: an AVIF reply must still land as a PNG file."""
    avif = _img("AVIF", (50, 50))
    monkeypatch.setattr(team_logos, "_chrome_batch", lambda urls, timeout=20.0: {urls[0]: avif})
    url = "https://img-cdn.hltv.org/teamlogo/avif.png?w=50"
    out = team_logos.download_images([url])
    assert out[url].startswith(b"\x89PNG")


def test_chrome_logo_accept_does_not_advertise_avif():
    assert "avif" not in team_logos.LOGO_ACCEPT.lower()
    assert "image/png" in team_logos.LOGO_ACCEPT
    src = (Path(__file__).resolve().parents[1] / "hltv_bot/team_logos.py").read_text(encoding="utf-8")
    assert "LOGO_ACCEPT" in src


def test_chrome_logo_batch_does_not_send_cookies():
    """A credentialed cross-site fetch is blocked; the card only needs the bytes."""
    src = (Path(__file__).resolve().parents[1] / "hltv_bot/team_logos.py").read_text(encoding="utf-8")
    assert 'credentials: "omit"' in src
    assert 'credentials: "include"' not in src


def test_truncated_cache_file_is_not_served(monkeypatch, tmp_path: Path):
    """A half-written PNG (header only) used to be trusted for 30 days."""
    monkeypatch.setattr(team_logos, "CACHE_DIR", tmp_path)
    broken = tmp_path / "9215.png"
    broken.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    assert team_logos.find_cached_stem(tmp_path, "9215") is None

    good = _real_png()
    monkeypatch.setattr(team_logos, "download_images", lambda urls: {urls[0]: good})
    uri = team_logos.team_logo_uri("9215", "https://img-cdn.hltv.org/teamlogo/mibr-night.png")
    assert uri.startswith("data:image/png;base64,")
    assert team_logos.find_cached_stem(tmp_path, "9215") is not None


def test_source_sidecar_tracks_the_url(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(team_logos, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(team_logos, "download_images", lambda urls: {urls[0]: _real_png()})
    team_logos.team_logo_uri("9215", "https://img-cdn.hltv.org/teamlogo/a.png")
    assert (tmp_path / "9215.src").read_text(encoding="utf-8") == "https://img-cdn.hltv.org/teamlogo/a.png"


def test_prune_removes_orphan_sidecars(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(team_logos, "CACHE_DIR", tmp_path)
    (tmp_path / "9999.src").write_text("https://x/y.png", encoding="utf-8")
    team_logos.prune_team_logos()
    assert not (tmp_path / "9999.src").exists()


def test_prune_drops_sidecar_with_its_image(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(team_logos, "CACHE_DIR", tmp_path)
    img = tmp_path / "9215.png"
    img.write_bytes(_real_png())
    (tmp_path / "9215.src").write_text("https://x/y.png", encoding="utf-8")
    old = time.time() - team_logos.MAX_AGE_SEC - 10
    import os

    os.utime(img, (old, old))
    assert team_logos.prune_team_logos() == 1
    assert not img.exists()
    assert not (tmp_path / "9215.src").exists()
