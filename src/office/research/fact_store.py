"""Database side of the fact-sheet builder: loads what the pure builder needs and stores the result.
Does not commit; the caller commits (or wraps it in a transaction)."""
from __future__ import annotations

import datetime as dt
import json

import yaml

from office.core.config import ROOT
from office.core.events import emit
from office.research import fact_sheet as fs


def _cfg() -> tuple[dict, dict]:
    f = yaml.safe_load((ROOT / "config" / "factsheet.yaml").read_text(encoding="utf-8"))
    s = yaml.safe_load((ROOT / "config" / "oddsapi.yaml").read_text(encoding="utf-8"))["settle"]
    return f, s


def _lines(conn, snapshot_id: int, event_id: str) -> list[dict]:
    rows = conn.execute("select bookmaker, market, side, point, price_decimal from oa_lines where snapshot_id=%s and event_id=%s",
                        (snapshot_id, event_id)).fetchall()
    return [{"bookmaker": r[0], "market": r[1], "side": r[2], "point": None if r[3] is None else float(r[3]),
             "price_decimal": float(r[4])} for r in rows]


def _hoops(conn, event: dict, as_of: dt.datetime, cfg: dict) -> dict | None:
    m = cfg["hoops"]
    snap = conn.execute(
        "select snapshot_id from hp_snapshots where abs(extract(epoch from (fetched_at - %s))) <= %s"
        " order by abs(extract(epoch from (fetched_at - %s))) limit 1", (as_of, m["snapshot_match_minutes"] * 60, as_of)).fetchone()
    if not snap:
        return None
    g = conn.execute("select game_id, start_time from hp_games where home_team=%s and away_team=%s"
                     " and abs(extract(epoch from (start_time - %s))) <= %s",
                     (event["home_team"], event["away_team"], event["commence_time"], m["start_match_minutes"] * 60)).fetchone()
    if not g:
        return None
    rows = conn.execute("select bookmaker, market, side, point, price_decimal from hp_lines where snapshot_id=%s and game_id=%s",
                        (snap[0], g[0])).fetchall()
    return {"start_time": g[1], "lines": [{"bookmaker": r[0], "market": r[1], "side": r[2],
                                           "point": None if r[3] is None else float(r[3]),
                                           "price_decimal": float(r[4])} for r in rows]}


def build_for_snapshot(conn, snapshot_id: int, *, store: bool = True) -> list[dict]:
    """Builds (and optionally stores) one fact sheet for every game in the snapshot that had not started when it was taken.
    Returns [{'event_id', 'flag', 'sheet'}]."""
    cfg, settle = _cfg()
    snap = conn.execute("select snapshot_id, kind, fetched_at from oa_snapshots where snapshot_id=%s", (snapshot_id,)).fetchone()
    if not snap:
        raise ValueError(f"no snapshot {snapshot_id}")
    snapshot = {"snapshot_id": snap[0], "kind": snap[1], "fetched_at": snap[2]}
    events = conn.execute(
        "select e.event_id, e.commence_time, e.home_team, e.away_team from oa_events e where e.commence_time > %s"
        " and exists (select 1 from oa_lines l where l.snapshot_id=%s and l.event_id=e.event_id) order by e.commence_time",
        (snap[2], snapshot_id)).fetchall()
    out = []
    for ev in events:
        event = {"event_id": ev[0], "commence_time": ev[1], "home_team": ev[2], "away_team": ev[3]}
        # Baseline for "how far has the market moved": the latest MORNING snapshot (within baseline_morning_max_hours)
        # that lists the game, so overnight drift from a previous night's closing is not counted; else the earliest one.
        base = conn.execute(
            "select s.snapshot_id, s.kind, s.fetched_at from oa_snapshots s where s.kind='morning' and s.fetched_at <= %s"
            " and s.fetched_at >= %s and exists (select 1 from oa_lines l where l.snapshot_id=s.snapshot_id and l.event_id=%s)"
            " order by s.fetched_at desc limit 1",
            (snap[2], snap[2] - dt.timedelta(hours=float(cfg.get("baseline_morning_max_hours", 24))), ev[0])).fetchone()
        if base is None:
            base = conn.execute(
                "select s.snapshot_id, s.kind, s.fetched_at from oa_snapshots s where s.fetched_at <= %s and exists"
                " (select 1 from oa_lines l where l.snapshot_id=s.snapshot_id and l.event_id=%s) order by s.fetched_at limit 1",
                (snap[2], ev[0])).fetchone()
        baseline = None
        if base:
            baseline = {"snapshot_id": base[0], "kind": base[1], "fetched_at": base[2], "lines": _lines(conn, base[0], ev[0])}
        prev = {}
        for side, team in (("home", ev[2]), ("away", ev[3])):
            r = conn.execute("select max(commence_time) from oa_events where (home_team=%s or away_team=%s) and commence_time < %s",
                             (team, team, ev[1])).fetchone()
            prev[side] = r[0]
        sheet = fs.build(event=event, lines=_lines(conn, snapshot_id, ev[0]), snapshot=snapshot, baseline=baseline,
                         hoops=_hoops(conn, event, snap[2], cfg), prev_tips=prev, cfg=cfg,
                         consensus_books=settle["consensus_books"], min_books=settle["min_books"])
        flag = sheet["movement"]["flag"]
        if store:
            conn.execute(
                "insert into fact_sheets(event_id, snapshot_id, kind, flag, sheet, sheet_hash) values (%s,%s,%s,%s,%s,%s)"
                " on conflict (event_id, snapshot_id) do nothing",
                (ev[0], snapshot_id, snap[1], flag, json.dumps(sheet), fs.sheet_hash(sheet)))
        out.append({"event_id": ev[0], "flag": flag, "sheet": sheet})
    return out


def build_after_snapshot(conn, now: dt.datetime, window: str, max_age_minutes: int = 15) -> dict:
    """Called by the tick right after an odds snapshot: builds sheets from the newest snapshot if it is fresh."""
    snap = conn.execute("select snapshot_id from oa_snapshots where fetched_at >= %s order by fetched_at desc limit 1",
                        (now - dt.timedelta(minutes=max_age_minutes),)).fetchone()
    if not snap:
        return {"built": 0, "skipped": "no fresh snapshot"}
    res = build_for_snapshot(conn, snap[0], store=True)
    flags = {k: sum(1 for r in res if r["flag"] == k) for k in ("none", "small", "big", "unknown")}
    emit(conn, agent="fact_clerk", department="stats", action=f"fact_sheets_{window}", state="working",
         message=f"{len(res)} fact sheets from the {window} snapshot; movement flags {flags}",
         payload={"snapshot_id": snap[0], "flags": flags})
    return {"built": len(res), "flags": flags}
