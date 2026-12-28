"""The scheduler tick for The Odds API. Run every ~5 minutes by the external timer; does whatever is due.

    python -m office.jobs.oa_tick              # run what is due
    python -m office.jobs.oa_tick --dry-run    # print the plan only (reads the database, calls nothing)
"""
from __future__ import annotations

import argparse
import datetime as dt
import time
import traceback
from pathlib import Path

import yaml

from office.core.config import ROOT, limits
from office.core.db import connect
from office.betting import control_bets, kelly, oa_settle, picks, sharp_shopper, shopper
from office.core.events import emit
from office.gateway import budget
from office.jobs import runlog
from office.jobs.oa_planner import UTC, Event, Task, bucket, plan
from office.providers import hoopsapi, oddsapi
from office.research import fact_store
from office.sports.nba import hp_store, oa_parse, oa_store

PROVIDER = "the_odds_api"


def load_cfg() -> dict:
    return yaml.safe_load(Path(ROOT / "config" / "oddsapi.yaml").read_text(encoding="utf-8"))["tick"]


def load_settle_cfg() -> dict:
    return yaml.safe_load(Path(ROOT / "config" / "oddsapi.yaml").read_text(encoding="utf-8"))["settle"]


def load_all_cfg() -> dict:
    return yaml.safe_load(Path(ROOT / "config" / "oddsapi.yaml").read_text(encoding="utf-8"))


def load_events(conn, now) -> list[Event]:
    rows = conn.execute("select event_id, commence_time, completed from oa_events where commence_time between %s and %s",
                        (now - dt.timedelta(hours=96), now + dt.timedelta(hours=72))).fetchall()
    return [Event(r[0], r[1], r[2]) for r in rows]


def execute(conn, task: Task, now: dt.datetime) -> tuple[bool, dict]:
    lim = limits()["odds"][PROVIDER]
    if task.kind == "events":
        t0 = time.time()
        body, usage = oddsapi.fetch_events()
        cost, est = oddsapi.cost_of(usage, 0)
        with conn.transaction():
            n = oa_store.upsert_events(conn, oa_parse.parse_events(body), now)
            budget.record(conn, PROVIDER, units=cost, ok=True, department="stats", priority=2,
                          latency_ms=int((time.time() - t0) * 1000), model="events")
        return True, {"events": n, "cost": cost}

    if task.kind == "odds":
        critical = task.window == "closing"
        d = budget.check(conn, PROVIDER, units=lim["cost_per_call"], priority=0 if critical else 1)
        if not d.ok:
            emit(conn, agent="api_budget_officer", department="management", action="odds_refused",
                 state="budget_exhausted", message=f"{task.window} snapshot refused: {d.reason}", severity="warn")
            return False, {"budget": d.reason}
        t0 = time.time()
        markets = "h2h,spreads,totals"
        body, usage = oddsapi.fetch_odds(markets)
        cost, est = oddsapi.cost_of(usage, lim["cost_per_call"])
        with conn.transaction():
            r = oa_store.save_snapshot(conn, body=body, kind=task.window, markets=markets, usage=usage, now=now)
            budget.record(conn, PROVIDER, units=cost, ok=True, department="stats", priority=0 if critical else 1,
                          latency_ms=int((time.time() - t0) * 1000), model=f"odds:{task.window}")
            emit(conn, agent="odds_clerk", department="stats", action=f"{task.window}_snapshot", state="working",
                 message=f"{task.window} snapshot: {r['events']} events, {r['lines']} prices, {cost:g} credits "
                         f"({usage.get('remaining')} left this month)", payload={**r, "cost": cost})
        return True, {**r, "cost": cost, "remaining": usage.get("remaining")}

    if task.kind == "scores":
        d = budget.check(conn, PROVIDER, units=lim["scores_cost"], priority=1)
        if not d.ok:
            return False, {"budget": d.reason}
        t0 = time.time()
        body, usage = oddsapi.fetch_scores(task.days)
        cost, est = oddsapi.cost_of(usage, lim["scores_cost"])
        with conn.transaction():
            n = oa_store.apply_scores(conn, body, now)
            budget.record(conn, PROVIDER, units=cost, ok=True, department="stats", priority=1,
                          latency_ms=int((time.time() - t0) * 1000), model="scores")
            emit(conn, agent="odds_clerk", department="stats", action="results", state="working",
                 message=f"results: {n} games completed ({cost:g} credits)", payload={"completed": n, "cost": cost})
        return True, {"completed": n, "cost": cost}
    raise ValueError(task.kind)


def run_hoops(conn, now: dt.datetime, window: str) -> dict:
    """Second feed: one HoopsAPI request at the same moment as an Odds API morning/closing snapshot."""
    if not load_all_cfg().get("hoops", {}).get("enabled"):
        return {"skipped": "disabled"}
    prio = 0 if window == "closing" else 1
    d = budget.check(conn, "hoopsapi", units=1, priority=prio)
    if not d.ok:
        emit(conn, agent="api_budget_officer", department="management", action="hoops_refused", state="budget_exhausted",
             message=f"HoopsAPI {window} snapshot refused: {d.reason}", severity="warn")
        return {"budget": d.reason}
    t0 = time.time()
    try:
        body, _ = hoopsapi.fetch_games()
    except hoopsapi.HoopsApiError as e:      # counted as a used request, to stay safely under the daily limit
        budget.record(conn, "hoopsapi", units=1, ok=False, department="stats", priority=prio, http_status=e.status,
                      latency_ms=int((time.time() - t0) * 1000), model=f"games:{window}")
        return {"error": str(e)[:150]}
    with conn.transaction():
        r = hp_store.save_snapshot(conn, body=body, kind=window, now=now)
        budget.record(conn, "hoopsapi", units=1, ok=True, department="stats", priority=prio, http_status=200,
                      latency_ms=int((time.time() - t0) * 1000), model=f"games:{window}")
        emit(conn, agent="odds_clerk", department="stats", action=f"hoops_{window}_snapshot", state="working",
             message=f"second feed {window}: {r['games']} games, {r['lines']} prices, pinnacle on {r['pinnacle_games']}",
             payload={k: v for k, v in r.items() if k != "books"})
    return {k: r[k] for k in ("games", "lines", "pinnacle_games")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    now = dt.datetime.now(UTC)
    cfg = load_cfg()
    with connect(autocommit=True) as conn:
        events = load_events(conn, now)
        tasks = plan(now, events, runlog.done_keys(conn), cfg)
        print(f"{now:%Y-%m-%d %H:%MZ} | events in view: {len(events)} | tasks due: {len(tasks)}")
        for t in tasks:
            print(f"  due: {t.kind:7s} window={t.window} days={t.days} keys={[k[1] for k in t.keys]}")
        if args.dry_run:
            return 0
        ran, failed = [], []
        for t in tasks:
            claimed = [k for k in t.keys if runlog.claim(conn, *k)]
            if not claimed:
                print(f"  skip {t.kind}: already claimed by another run")
                continue
            try:
                ok, detail = execute(conn, t, now)
            except Exception as e:  # noqa: BLE001
                ok, detail = False, {"error": f"{type(e).__name__}: {str(e)[:200]}"}
                traceback.print_exc(limit=2)
            if ok and t.kind == "odds" and t.window == "morning":
                try:   # control bettor: pipeline check only (labelled control_*, excluded from the gates)
                    allc = load_all_cfg()
                    bank = yaml.safe_load(Path(ROOT / "config" / "bankroll.yaml").read_text(encoding="utf-8"))
                    with conn.transaction():
                        cb = control_bets.run(conn, now, allc["control"], allc["settle"], kelly.rules_from_config(bank),
                                              float(bank["starting_bankroll"]))
                    detail["control"] = cb
                    print(f"  control bets: {cb}")
                except Exception as e:  # noqa: BLE001
                    detail["control_error"] = f"{type(e).__name__}: {str(e)[:150]}"
                    print(f"  control bets failed: {detail['control_error']}")
            if ok and t.kind == "odds" and t.window == "morning":
                try:   # line shopper: a price bettor with real quarter-Kelly stakes (agent bettor_shopper)
                    allc = load_all_cfg()
                    bank = yaml.safe_load(Path(ROOT / "config" / "bankroll.yaml").read_text(encoding="utf-8"))
                    with conn.transaction():
                        sb = shopper.run(conn, now, allc["shopper"], allc["settle"], kelly.rules_from_config(bank),
                                         float(bank["starting_bankroll"]),
                                         risk_cfg=allc.get("risk"))
                    detail["shopper"] = sb
                    print(f"  shopper bets: {sb}")
                except Exception as e:  # noqa: BLE001
                    detail["shopper_error"] = f"{type(e).__name__}: {str(e)[:150]}"
                    print(f"  shopper failed: {detail['shopper_error']}")
            if ok and t.kind == "odds" and t.window == "morning":
                try:   # forced pick per game (control_picks): a baseline so every game has an entry; excluded from the gates
                    allc = load_all_cfg()
                    bank = yaml.safe_load(Path(ROOT / "config" / "bankroll.yaml").read_text(encoding="utf-8"))
                    with conn.transaction():
                        pk = picks.run(conn, now, allc["picks"], allc["settle"], kelly.rules_from_config(bank),
                                       float(bank["starting_bankroll"]))
                    detail["picks"] = pk
                    print(f"  picks: {pk}")
                except Exception as e:  # noqa: BLE001
                    detail["picks_error"] = f"{type(e).__name__}: {str(e)[:150]}"
                    print(f"  picks failed: {detail['picks_error']}")
            if ok and t.kind == "odds":
                try:   # second price feed; a failure here must never fail the main task
                    detail["hoops"] = run_hoops(conn, now, t.window)
                    print(f"  hoops: {detail['hoops']}")
                except Exception as e:  # noqa: BLE001
                    detail["hoops_error"] = f"{type(e).__name__}: {str(e)[:150]}"
                    print(f"  hoops failed: {detail['hoops_error']}")
            if ok and t.kind == "odds" and t.window == "morning":
                try:   # sharp shopper: best US-book price vs Pinnacle's fair price (needs the second feed just saved above)
                    allc = load_all_cfg()
                    bank = yaml.safe_load(Path(ROOT / "config" / "bankroll.yaml").read_text(encoding="utf-8"))
                    hcfg = fact_store._cfg()[0]["hoops"]
                    with conn.transaction():
                        sp = sharp_shopper.run(conn, now, allc["sharp"], hcfg, kelly.rules_from_config(bank),
                                               float(bank["starting_bankroll"]), risk_cfg=allc.get("risk"))
                    detail["sharp"] = sp
                    print(f"  sharp shopper bets: {sp}")
                except Exception as e:  # noqa: BLE001
                    detail["sharp_error"] = f"{type(e).__name__}: {str(e)[:150]}"
                    print(f"  sharp shopper failed: {detail['sharp_error']}")
            if ok and t.kind == "odds":
                try:   # plain-code fact sheets for the research agents; never fails the main task
                    with conn.transaction():
                        detail["fact_sheets"] = fact_store.build_after_snapshot(conn, now, t.window)
                    print(f"  fact sheets: {detail['fact_sheets']}")
                except Exception as e:  # noqa: BLE001
                    detail["fact_sheets_error"] = f"{type(e).__name__}: {str(e)[:150]}"
                    print(f"  fact sheets failed: {detail['fact_sheets_error']}")
            for k in claimed:
                runlog.finish(conn, k[0], k[1], ok, detail)
            (ran if ok else failed).append(t.kind + (f":{t.window}" if t.window else ""))
        try:   # database only, no credits: closing values for started games, grading for finished ones
            with conn.transaction():
                c = oa_settle.record_closes(conn, now, load_settle_cfg())
                g = oa_settle.grade_finished(conn, now)
            if g or c["closed"]:
                print(f"settle: {c} graded={g}")
        except Exception as e:  # noqa: BLE001
            failed.append("settle")
            print(f"settle failed: {type(e).__name__}: {str(e)[:200]}")
        conn.execute("insert into job_runs (job, window_key, status, finished_at) values ('tick',%s,'ok',now())"
                     " on conflict (job, window_key) do update set finished_at=now(), status='ok'", (bucket(now, 5),))
        print(f"ran: {ran} | failed: {failed}")
        return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
