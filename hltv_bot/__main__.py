from __future__ import annotations

import argparse
import logging
import os
import sys


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="HLTV match list and Telegram bot")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("matches", help="fetch the match list from the keeper tab")
    sub.add_parser("bot", help="run Telegram long-poll bot")

    args = p.parse_args(argv)

    if args.cmd == "matches":
        from hltv_bot.matches import fetch_matches

        for row in fetch_matches():
            print(("LIVE " if row["live"] == "1" else "     ") + row["id"], row["title"])
        return 0
    if args.cmd == "bot":
        from hltv_bot.bot import bot_from_env

        level_name = (os.environ.get("HLTV_LOG") or "DEBUG").upper()
        level = getattr(logging, level_name, logging.DEBUG)
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
            stream=sys.stdout,
            force=True,
        )
        logging.getLogger("weasyprint").setLevel(logging.ERROR)
        logging.getLogger("fontTools").setLevel(logging.ERROR)
        logging.getLogger("hltv_bot").info("log level=%s", level_name)
        bot_from_env().run()
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
