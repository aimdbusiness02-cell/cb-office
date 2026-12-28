"""The data_collector: runs the scouts for one game and compiles ONE sourced sheet. A topic without a verified source is
reported as 'no_source' (never guessed). Scouts write events so the office shows real work. Event messages never carry prices."""
from __future__ import annotations

import datetime as dt
import time

from . import news, sources
from . import sheet as sh

TOPIC_AGENT = {"injuries": "injury_scout", "lineups": "lineup_scout", "news": "news_scout", "stats": "stats_scout"}


def collect_game(game: dict, cfg: dict, gw, now: dt.datetime, emit=None, fetch_news=news.fetch_gdelt, sleep=time.sleep) -> dict:
    """emit(agent, department, action, state, message) is optional. Returns the compiled sheet."""
    say = emit or (lambda *a, **k: None)
    sections: dict[str, dict] = {}
    credits: list[str] = []
    for topic in sh.TOPICS:
        ccfg = cfg["collectors"][topic]
        ok, why = sources.check(cfg, ccfg.get("source"), topic)
        if not ok:
            sections[topic] = sh.section(topic, "no_source", note=why)
            continue
        src = cfg["sources"][ccfg["source"]]
        if topic == "news":
            say(ccfg["agent"], "stats", "scout_news", "working", f"reading headlines: {game['away']} at {game['home']}")
            sections[topic] = news.scout(game, ccfg, src, gw, now, fetch=fetch_news, sleep=sleep)
            if src.get("credit"):
                credits.append(src["credit"])
        else:  # a source was approved but no scout code exists for the topic yet
            sections[topic] = sh.section(topic, "no_source", note="source approved but no scout is implemented yet")
    sheet = sh.compile_sheet(game, sections, now, credits)
    done = ", ".join(f"{t} {sheet['sections'][t]['status']}" for t in sh.TOPICS)
    say(cfg["compiler"]["agent"], cfg["compiler"]["department"], "compile_intel", "working",
        f"compiled intel sheet: {game['away']} at {game['home']} ({done})")
    return sheet
