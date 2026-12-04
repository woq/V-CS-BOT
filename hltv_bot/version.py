"""Version and build stamp for /status.

Optional ``hltv_bot/build_info.py`` or ``HLTV_BUILD_*`` env overrides the
pyproject version. A dev checkout falls back to the pyproject version.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

UNKNOWN = "-"


def _env_parts() -> tuple[str, str, str]:
    return (
        (os.environ.get("HLTV_BUILD_VERSION") or "").strip(),
        (os.environ.get("HLTV_BUILD_COMMIT") or "").strip(),
        (os.environ.get("HLTV_BUILD_AT") or "").strip(),
    )


def _generated_parts() -> tuple[str, str, str]:
    try:
        from hltv_bot.build_info import BUILT_AT, COMMIT, VERSION
    except Exception:
        return ("", "", "")
    return (str(VERSION or ""), str(COMMIT or ""), str(BUILT_AT or ""))


def _pyproject_version() -> str:
    path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    match = re.search(r"(?m)^\s*version\s*=\s*[\"']([^\"']+)[\"']", text)
    return match.group(1).strip() if match else ""


def build_stamp() -> dict[str, str]:
    """Return {version, commit, built_at}. built_at is ISO-ish local build time."""
    env_version, env_commit, env_at = _env_parts()
    gen_version, gen_commit, gen_at = _generated_parts()
    version = env_version or gen_version or _pyproject_version() or "dev"
    commit = env_commit or gen_commit
    built_at = env_at or gen_at
    return {
        "version": version,
        "commit": commit or UNKNOWN,
        "built_at": built_at or UNKNOWN,
    }
