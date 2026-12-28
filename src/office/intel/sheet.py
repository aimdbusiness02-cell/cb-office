"""The intel sheet: one per game, built from sections that scouts return. PURE. Every item has an id, a link and a time;
a topic with no usable source says so, and is listed as a blind spot. Nothing is ever filled in from memory."""
from __future__ import annotations

import datetime as dt
import hashlib
import json

TOPICS = ("injuries", "lineups", "news", "stats")
OK_STATES = ("ok", "ok_no_summary")


def section(topic: str, status: str, *, source: str | None = None, items: list | None = None, summary: list | None = None,
            note: str = "", no_read: bool = False) -> dict:
    return {"topic": topic, "status": status, "source": source, "items": items or [], "summary": summary or [],
            "no_read": no_read, "note": note}


def compile_sheet(game: dict, sections: dict[str, dict], now: dt.datetime, credits: list[str]) -> dict:
    """game = {event_id, home, away, tip_utc}. Sections missing from the input are recorded as 'no_source'."""
    full = {t: sections.get(t) or section(t, "no_source", note="collector did not run") for t in TOPICS}
    blind = [f"{t}: {s['note'] or s['status']}" for t, s in full.items() if s["status"] not in OK_STATES]
    return {"game": game, "as_of": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds"),
            "sections": full, "blind_spots": blind, "credits": sorted(set(credits))}


def item_ids(sheet: dict) -> set[str]:
    return {i["id"] for s in sheet["sections"].values() for i in s["items"]}


def sheet_hash(sheet: dict) -> str:
    body = {k: v for k, v in sheet.items() if k != "as_of"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:16]


def render(sheet: dict) -> str:
    g = sheet["game"]
    out = [f"{g['away']} @ {g['home']}   tip {g['tip_utc']}   sheet as of {sheet['as_of']}"]
    for t in TOPICS:
        s = sheet["sections"][t]
        out.append(f"\n== {t.upper()}: {s['status']}" + (f"  ({s['note']})" if s["note"] else ""))
        for p in s["summary"]:
            out.append(f"   * {p['text']}  [{', '.join(p['cited'])}]")
        if s["no_read"]:
            out.append("   (scout: no read, nothing useful in the headlines)")
        for i in s["items"]:
            out.append(f"   {i['id']:14} {i['published'][:16]}  {i['domain'][:24]:24}  {i['title'][:90]}")
    if sheet["credits"]:
        out.append("\n" + "\n".join(sheet["credits"]))
    return "\n".join(out)
