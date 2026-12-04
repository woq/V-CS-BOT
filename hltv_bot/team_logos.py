"""Team logos taken from the matches page, cached on disk, pruned by age."""

from __future__ import annotations

import base64
import hashlib
import logging
import time
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger("hltv_bot.team_logos")

CACHE_DIR = Path("data/team_logos")
TEAM_LOGO_MAX_AGE_SEC = 30 * 24 * 3600
EVENT_LOGO_MAX_AGE_SEC = 30 * 24 * 3600
MAX_AGE_SEC = TEAM_LOGO_MAX_AGE_SEC
_MAX_BYTES = 1_500_000

_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}
_EXT = {
    "png": ".png",
    "jpg": ".jpg",
    "gif": ".gif",
    "webp": ".webp",
    "svg": ".svg",
}


def logo_cache_key(url: str) -> str:
    parts = urlsplit((url or "").strip())
    ident = (parts.netloc + parts.path).lower()
    return hashlib.sha1(ident.encode()).hexdigest()[:20]


def _find_cached(key: str) -> Path | None:
    return find_cached_stem(CACHE_DIR, key)


def cached_data_uri(url: str) -> str:
    """Return a data URI for a cached logo. Touches the file so prune keeps it."""
    path = _find_cached(logo_cache_key(url))
    if path is None:
        return ""
    return data_uri_for(path)


def prune_image_dir(directory: Path, max_age: float = TEAM_LOGO_MAX_AGE_SEC) -> int:
    """Delete cached images in directory that have not been used within max_age."""
    if not directory.exists():
        return 0
    now = time.time()
    removed = 0
    for path in directory.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() == ".src":
            # Sidecar without its image would force a pointless refetch forever.
            stem = path.stem
            if not any((directory / f"{stem}{ext}").is_file() for ext in _MIME):
                try:
                    path.unlink()
                except OSError:
                    pass
            continue
        if path.suffix.lower() not in _MIME:
            continue
        try:
            if now - path.stat().st_mtime > max_age:
                path.unlink()
                removed += 1
                sidecar = directory / f"{path.stem}.src"
                sidecar.unlink(missing_ok=True)
        except OSError:
            continue
    if removed:
        log.info("image cache pruned dir=%s n=%s", directory, removed)
    return removed


def prune_team_logos(max_age: float = TEAM_LOGO_MAX_AGE_SEC) -> int:
    """Delete team logos unused for max_age (default 90 days)."""
    return prune_image_dir(CACHE_DIR, max_age)


_INTACT_MEMO: dict[str, tuple[float, int, bool]] = {}


def find_cached_stem(directory: Path, stem: str) -> Path | None:
    if not stem or not directory.exists():
        return None
    for ext in _MIME:
        path = directory / f"{stem}{ext}"
        try:
            st = path.stat()
        except OSError:
            continue
        if st.st_size <= 40:
            continue
        if _intact_cached(path, st.st_mtime, st.st_size):
            return path
    return None


def _intact_cached(path: Path, mtime: float, size: int) -> bool:
    """Decoding every logo on every card would be wasteful; memoise by mtime+size."""
    key = str(path)
    hit = _INTACT_MEMO.get(key)
    if hit and hit[0] == mtime and hit[1] == size:
        return hit[2]
    ok = _intact(path, check_pixels=True)
    if len(_INTACT_MEMO) > 4000:
        _INTACT_MEMO.clear()
    _INTACT_MEMO[key] = (mtime, size, ok)
    return ok


def _intact(path: Path, check_pixels: bool = False) -> bool:
    """A cached file must still parse. Truncated downloads used to linger for 30 days."""
    try:
        data = path.read_bytes()
    except OSError:
        return False
    kind = _sniff(data)
    if kind is None:
        return False
    if kind == "svg":
        low = data.lower()
        return b"</svg>" in low or low.rstrip().endswith(b"/svg>")
    if not check_pixels:
        return True
    return _pixels_ok(data)


def data_uri_for(path: Path, *, touch: bool = True) -> str:
    """Read an image file as a data URI. Touch keeps URL-keyed files from prune."""
    mime = _MIME.get(path.suffix.lower(), "")
    if not mime:
        return ""
    try:
        data = path.read_bytes()
        if touch:
            path.touch()
    except OSError:
        return ""
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{b64}"


def save_image(directory: Path, stem: str, data: bytes) -> Path | None:
    kind = _sniff(data)
    if not kind or not stem:
        return None
    if kind in ("webp", "avif"):
        # The card paints PNG; never let a raw WebP/AVIF reach the cache.
        data = _png_from_any(data) or b""
        if not data:
            return None
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / f"{stem}{_EXT[kind]}"
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    try:
        tmp.write_bytes(data)
        tmp.replace(dest)
    except OSError as e:
        log.debug("image save failed stem=%s: %s", stem, e)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return None
    return dest


_CHROME_BATCH = 40
LOGO_ACCEPT = "image/png,image/webp,image/svg+xml,image/*;q=0.8,*/*;q=0.5"


def _pixels_ok(data: bytes) -> bool:
    """A logo that cannot be decoded is the same as no logo."""
    try:
        import io

        from PIL import Image

        image = Image.open(io.BytesIO(data))
        image.load()
        return image.size[0] > 0 and image.size[1] > 0
    except Exception:
        return False


def download_images(urls: list[str]) -> dict[str, bytes]:
    """Fetch every URL. Plain GET runs in parallel; non-images fall through to Chrome."""
    return _download_many(urls)


def _age_ok(path: Path, max_age: float) -> bool:
    try:
        return time.time() - path.stat().st_mtime <= max_age
    except OSError:
        return False


def _source_path(directory: Path, stem: str) -> Path:
    """Sidecar that remembers which URL a cached image came from."""
    return directory / f"{stem}.src"


def _remember_source(directory: Path, stem: str, url: str) -> None:
    try:
        _source_path(directory, stem).write_text(url, encoding="utf-8")
    except OSError:
        pass


def _source_matches(directory: Path, stem: str, url: str) -> bool:
    """True when the cache holds this exact URL. A new URL means new artwork.

    Without this, HLTV switching a team from day-only to night-only art kept the
    old near-invisible logo for the full 30-day window.
    """
    if not url:
        return True
    try:
        return _source_path(directory, stem).read_text(encoding="utf-8").strip() == url
    except OSError:
        return False


def ensure_id_logos(directory: Path, pairs: list[tuple[str, str]], max_age: float) -> None:
    """Cache one image per stable id, keyed by both id and source URL."""
    pending: list[tuple[str, str]] = []
    seen: set[str] = set()
    for stem, url in pairs:
        stem = (stem or "").strip()
        url = (url or "").strip()
        if not stem or stem in seen:
            continue
        seen.add(stem)
        path = find_cached_stem(directory, stem)
        if path is not None and _age_ok(path, max_age) and _source_matches(directory, stem, url):
            continue
        if not url:
            continue
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = "https://www.hltv.org" + url
        pending.append((stem, url))
    if not pending:
        return
    fetched = download_images([url for _, url in pending])
    for stem, url in pending:
        data = fetched.get(url)
        if data and save_image(directory, stem, data) is not None:
            _remember_source(directory, stem, url)


def id_logo_uri(directory: Path, stem: str, url: str, max_age: float) -> str:
    """Return the cached image for `stem`, downloading `url` when missing or old."""
    stem = (stem or "").strip()
    if not stem:
        return ""
    ensure_id_logos(directory, [(stem, url)], max_age)
    path = find_cached_stem(directory, stem)
    if path is None:
        return ""
    return data_uri_for(path, touch=False)


def team_logo_uri(team_id: str, url: str) -> str:
    """Night (or only) logo for a team, cached by team id for 30 days."""
    stem = "".join(ch for ch in str(team_id or "") if ch.isdigit())
    if not stem:
        return ""
    return id_logo_uri(CACHE_DIR, stem, url, TEAM_LOGO_MAX_AGE_SEC)


def ensure_team_logos(urls: list[str]) -> None:
    """Download logos missing from disk. Prunes stale files first."""
    prune_team_logos()
    missing: list[str] = []
    seen: set[str] = set()
    for raw in urls:
        url = (raw or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        path = _find_cached(logo_cache_key(url))
        if path is not None:
            try:
                path.touch()
            except OSError:
                pass
            continue
        missing.append(url)
    if not missing:
        return
    fetched = download_images(missing)
    for url, data in fetched.items():
        if save_image(CACHE_DIR, logo_cache_key(url), data) is None:
            log.debug("team logo not an image url=%s bytes=%s", url, len(data))


def _sniff(data: bytes) -> str | None:
    if len(data) < 40:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"avif", b"avis"):
        return "avif"
    head = data[:300].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return "svg"
    return None


def _png_from_any(data: bytes) -> bytes | None:
    """img-cdn returns WebP/AVIF for a .png URL. Both cards paint PNG only."""
    try:
        import io

        from PIL import Image

        image = Image.open(io.BytesIO(data))
        image.load()
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA")
        out = io.BytesIO()
        image.save(out, format="PNG")
        return out.getvalue()
    except Exception as e:
        log.debug("image convert failed: %s", e)
        return None


def _as_image(data: bytes | None) -> bytes | None:
    if not data:
        return None
    kind = _sniff(data)
    if kind is None:
        return None
    if kind in ("webp", "avif"):
        png = _png_from_any(data)
        if png and _sniff(png) == "png":
            return png
        return None
    if kind != "svg" and not _pixels_ok(data):
        return None
    return data


def _download_many(urls: list[str]) -> dict[str, bytes]:
    unique: list[str] = []
    seen: set[str] = set()
    for url in urls:
        if url and url not in seen:
            seen.add(url)
            unique.append(url)
    out: dict[str, bytes] = {}
    for start in range(0, len(unique), _CHROME_BATCH):
        batch = unique[start : start + _CHROME_BATCH]
        for url, data in _chrome_batch(batch).items():
            img = _as_image(data)
            if img:
                out[url] = img
    return out


def _chrome_batch(urls: list[str], timeout: float = 20.0) -> dict[str, bytes]:
    """Fetch images inside the keeper tab. Credentials stay off so the CDN answers."""
    try:
        import json

        from hltv_bot.cdp import DEFAULT_CDP, _connect_ws, _list_pages, _pick_keeper_page
    except Exception as e:
        log.debug("team logo chrome import failed: %s", e)
        return {}
    try:
        pages = _list_pages(DEFAULT_CDP, min(timeout, 3.0))
        page = _pick_keeper_page(pages)
        if not page or not page.get("webSocketDebuggerUrl"):
            return {}
        client = _connect_ws(str(page["webSocketDebuggerUrl"]), timeout)
    except Exception as e:
        log.debug("team logo chrome attach failed: %s", e)
        return {}
    js = """(async () => {
      const urls = %s;
      const out = {};
      await Promise.all(urls.map(async (u) => {
        try {
          const res = await fetch(u, {credentials: "omit", redirect: "follow", headers: {Accept: %s}});
          if (!res.ok) return;
          const buf = new Uint8Array(await res.arrayBuffer());
          if (buf.length < 40 || buf.length > %s) return;
          let bin = "";
          const step = 0x8000;
          for (let i = 0; i < buf.length; i += step) {
            bin += String.fromCharCode.apply(null, buf.subarray(i, i + step));
          }
          out[u] = btoa(bin);
        } catch (e) {}
      }));
      return out;
    })()""" % (json.dumps(urls), json.dumps(LOGO_ACCEPT), _MAX_BYTES)
    try:
        try:
            client.call("Runtime.enable", timeout=min(timeout, 3.0))
        except Exception:
            pass
        res = client.call(
            "Runtime.evaluate",
            {"expression": js, "awaitPromise": True, "returnByValue": True},
            timeout=timeout,
        )
        val = res.get("result", {}).get("value") if isinstance(res, dict) else None
        if not isinstance(val, dict):
            return {}
        decoded: dict[str, bytes] = {}
        for url, b64 in val.items():
            if not isinstance(b64, str) or not b64:
                continue
            try:
                decoded[str(url)] = base64.b64decode(b64)
            except Exception:
                continue
        return decoded
    except Exception as e:
        log.debug("team logo chrome batch failed: %s", e)
        return {}
    finally:
        try:
            client.ws.close()
        except Exception:
            pass
