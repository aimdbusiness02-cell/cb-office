"""Hourly watchdog. Read-only: looks at the heartbeat, the credit balance and ungraded games, prints what it finds, and
exits 1 when something looks wrong, so the GitHub workflow FAILS and GitHub emails the repo owner. No alert service,
no keys beyond the database URL. Run by hand: python -m office.jobs.watchdog"""
from __future__ import annotations

import datetime as dt
import sys

import yaml

from office.core.config import ROOT, load_env


def in_window(now: dt.datetime, cfg: dict) -> bool:
    s, e = cfg["window_utc"]["start_hour"], cfg["window_utc"]["end_hour"]
    h = now.hour
    return (s <= h or h < e) if s > e else (s <= h < e)


def minutes_into_window(now: dt.datetime, cfg: dict) -> float:
    s = cfg["window_utc"]["start_hour"]
    start = now.replace(hour=s, minute=0, second=0, microsecond=0)
    if start > now:
        start -= dt.timedelta(days=1)
    return (now - start).total_seconds() / 60


def evaluate(now: dt.datetime, *, last_tick: dt.datetime | None, credits: float | None, pending_hours: list[float],
             cfg: dict) -> list[str]:
    """Returns a list of problems (empty = all fine). Pure: no database."""
    problems: list[str] = []
    if in_window(now, cfg) and minutes_into_window(now, cfg) >= cfg["grace_minutes_after_window_start"]:
        if last_tick is None:
            problems.append("no tick has ever been recorded")
        else:
            age = (now - last_tick).total_seconds() / 60
            if age > cfg["max_tick_age_minutes"]:
                problems.append(f"last tick was {age:.0f} min ago (limit {cfg['max_tick_age_minutes']}): the timer or the tick workflow is down")
    if credits is not None and credits < cfg["min_credits_remaining"]:
        problems.append(f"only {credits:.0f} provider credits remaining (limit {cfg['min_credits_remaining']})")
    stuck = [h for h in pending_hours if h > cfg["max_pending_result_hours"]]
    if stuck:
        problems.append(f"{len(stuck)} finished game(s) still ungraded more than {cfg['max_pending_result_hours']} h after tip-off")
    return problems


def main() -> int:
    from office.core.db import connect      # imported here so the pure checks can be tested without a database driver

    load_env()
    cfg = yaml.safe_load((ROOT / "config" / "watchdog.yaml").read_text(encoding="utf-8"))
    now = dt.datetime.now(dt.timezone.utc)
    with connect(autocommit=True) as c:
        hb = c.execute("select max(finished_at) from job_runs where job='tick'").fetchone()[0]
        bal = c.execute("select credits_remaining from oa_snapshots where credits_remaining is not null"
                        " order by fetched_at desc limit 1").fetchone()
        pend = [float(r[0]) for r in c.execute(
            "select extract(epoch from (now() - commence_time))/3600 from oa_events where not completed"
            " and commence_time < now() - interval '1 hour' and commence_time > now() - interval '72 hours'").fetchall()]
    problems = evaluate(now, last_tick=hb, credits=None if bal is None else float(bal[0]), pending_hours=pend, cfg=cfg)
    print(f"watchdog {now:%Y-%m-%d %H:%MZ}: last tick {hb:%H:%MZ}" if hb else f"watchdog {now:%Y-%m-%d %H:%MZ}: no tick on record",
          f"| credits {None if bal is None else float(bal[0]):.0f}" if bal else "", f"| ungraded games past tip: {len(pend)}")
    for p in problems:
        print("PROBLEM:", p)
    if not problems:
        print("all fine")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
