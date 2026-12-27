"""Bet recorder, grader, closing-value recorder and bankroll. The only code that writes bets and the ledger.
Paper betting only. Every function takes an open connection and does NOT commit: the caller commits."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from office.betting import clv as clv_mod
from office.betting import grading, kelly, narrate

OTHER = {"home": "away", "away": "home", "over": "under", "under": "over"}
SIDES = {"moneyline": ("home", "away"), "spread": ("home", "away"), "total": ("over", "under")}


def _f(x):
    return None if x is None else float(x)


def ensure_started(conn, starting_bankroll: float, now: dt.datetime) -> None:
    if conn.execute("select count(*) from bankroll_ledger where kind='start'").fetchone()[0] == 0:
        conn.execute("insert into bankroll_ledger(at, kind, amount, note) values (%s,'start',%s,'paper bankroll start')",
                     (now, starting_bankroll))


def bankroll(conn, before: dt.datetime | None = None) -> float:
    if before is None:
        r = conn.execute("select coalesce(sum(amount),0) from bankroll_ledger").fetchone()
    else:
        # the starting deposit always counts, even when it was made on the same day (the first day of betting)
        r = conn.execute("select coalesce(sum(amount),0) from bankroll_ledger where kind='start' or at < %s",
                         (before,)).fetchone()
    return float(r[0])


def _day_bounds(now: dt.datetime, tz_name: str) -> tuple[dt.datetime, dt.datetime]:
    tz = ZoneInfo(tz_name)
    local = now.astimezone(tz)
    start = dt.datetime.combine(local.date(), dt.time(0, 0), tzinfo=tz)
    return start, start + dt.timedelta(days=1)


def place_bet(conn, *, now: dt.datetime, bet: dict, rules: kelly.Rules, tz_name: str = "America/New_York",
              flat_stake: float | None = None, max_stake: float | None = None) -> dict:
    """bet needs: game_date, home_team, away_team, tip_time, market, side, line, decimal_odds, p_win, p_lose,
    model_id, agent (optional: p_lo, p_hi, reasoning, odds_source, odds_snapshot_at). Returns
    {'placed': bool, 'reason': str, 'bet_id': int|None, 'stake': float}."""
    m, side = bet["market"], bet["side"]
    if m not in SIDES or side not in SIDES[m]:
        raise ValueError(f"bad market/side: {m}/{side}")
    if m != "moneyline" and bet.get("line") is None:
        raise ValueError("spread and total bets need a line")
    if now >= bet["tip_time"]:
        return {"placed": False, "reason": "game already started", "bet_id": None, "stake": 0.0}
    d0, d1 = _day_bounds(now, tz_name)
    bank = bankroll(conn)
    day_start_bank = bankroll(conn, before=d0)
    staked_today = float(conn.execute(
        "select coalesce(sum(stake),0) from bets where placed_at >= %s and placed_at < %s and status <> 'void'",
        (d0, d1)).fetchone()[0])
    if flat_stake is not None:
        # CONTROL bets only (pipeline checks): a fixed stake that bypasses Kelly but still obeys the daily cap.
        if not str(bet["agent"]).startswith("control_"):
            raise ValueError("flat stakes are only for agents named control_*")
        room = rules.max_day_fraction * day_start_bank - staked_today
        s = ({"stake": float(flat_stake), "kelly_full": None, "reason": "control flat stake"}
             if room >= flat_stake and bank >= flat_stake else
             {"stake": 0.0, "kelly_full": None, "reason": "daily exposure cap reached"})
    else:
        s = kelly.stake(bank, bet["p_win"], bet["p_lose"], bet["decimal_odds"], rules, day_start_bank, staked_today)
    if max_stake is not None and s["stake"] > 0:        # set by the risk officer (see risk.py)
        capped = kelly._floor_cents(min(s["stake"], max_stake))
        if capped < rules.min_stake:
            s = {"stake": 0.0, "kelly_full": s["kelly_full"], "reason": "risk officer: exposure cap leaves no room"}
        elif capped < s["stake"]:
            s = {**s, "stake": capped, "reason": "risk cap"}
    if s["stake"] <= 0:
        return {"placed": False, "reason": s["reason"], "bet_id": None, "stake": 0.0}
    game_ref = f"{bet['game_date'].isoformat()}|{bet['home_team']}|{bet['away_team']}"
    row = conn.execute(
        "insert into bets(placed_at, game_ref, game_date, home_team, away_team, tip_time, market, side, line, decimal_odds,"
        " stake, kelly_full, sizing_reason, p_win, p_lose, p_lo, p_hi, model_id, agent, reasoning, odds_source, odds_snapshot_at,"
        " event_id)"
        " values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
        " on conflict (game_ref, market, side, line, agent) do nothing returning bet_id",
        (now, game_ref, bet["game_date"], bet["home_team"], bet["away_team"], bet["tip_time"], m, side, bet.get("line"),
         bet["decimal_odds"], s["stake"], s["kelly_full"], s["reason"], bet["p_win"], bet["p_lose"], bet.get("p_lo"),
         bet.get("p_hi"), bet["model_id"], bet["agent"], bet.get("reasoning"), bet.get("odds_source"),
         bet.get("odds_snapshot_at"), bet.get("event_id"))).fetchone()
    if row is None:
        return {"placed": False, "reason": "duplicate bet", "bet_id": None, "stake": 0.0}
    narrate.bet_placed(conn, bet, row[0])
    return {"placed": True, "reason": s["reason"], "bet_id": row[0], "stake": s["stake"]}


def grade_game(conn, *, game_ref: str, home_score: int, away_score: int, final: bool, now: dt.datetime) -> int:
    """Grades every OPEN bet on the game from the final score and writes one ledger entry per bet."""
    rows = conn.execute("select bet_id, market, side, line, decimal_odds, stake from bets"
                        " where game_ref=%s and status='open' order by bet_id", (game_ref,)).fetchall()
    n = 0
    for bet_id, m, side, line, d, stake in rows:
        d, stake, line = float(d), float(stake), _f(line)
        if m == "moneyline":
            r = grading.grade_moneyline(side, home_score, away_score, stake, d, final)
        elif m == "spread":
            r = grading.grade_spread(side, line, home_score, away_score, stake, d, final)
        else:
            r = grading.grade_total(side, line, home_score, away_score, stake, d, final)
        conn.execute("update bets set status='graded', outcome=%s, profit=%s, home_score=%s, away_score=%s, graded_at=%s"
                     " where bet_id=%s", (r.outcome, r.profit, home_score, away_score, now, bet_id))
        conn.execute("insert into bankroll_ledger(at, kind, bet_id, amount, note) values (%s,'settle',%s,%s,%s)",
                     (now, bet_id, r.profit, r.outcome))
        n += 1
    narrate.bets_graded(conn, n, game_ref)
    return n


def record_close(conn, *, game_ref: str, market: str, close_line, close_odds: dict,
                 snapshot_at: dt.datetime) -> int:
    """close_odds = {'home': d, 'away': d} or {'over': d, 'under': d}: the two closing prices of that market.
    close_line is a number, or a dict {side: line} when the two sides have different handicaps (spreads).
    Writes closing prices and CLV (or the reason it is not comparable) on every bet of that game and market."""
    rows = conn.execute("select bet_id, side, line, decimal_odds from bets where game_ref=%s and market=%s",
                        (game_ref, market)).fetchall()
    n = 0
    for bet_id, side, bet_line, d in rows:
        own, other = close_odds[side], close_odds[OTHER[side]]
        cl = close_line.get(side) if isinstance(close_line, dict) else close_line
        r = clv_mod.clv_for_bet(market, _f(bet_line), cl, float(d), own, other)
        conn.execute("update bets set close_odds_own=%s, close_odds_other=%s, close_line=%s, closing_snapshot_at=%s,"
                     " clv=%s, clv_note=%s where bet_id=%s",
                     (own, other, cl, snapshot_at, r["clv"], r["reason"], bet_id))
        n += 1
    return n


def summary(conn, scope: str = "real") -> dict:
    """scope: 'real' = every agent except control_* (this is what the gates use), 'control' = control_* only, 'all'."""
    cond = {"real": "and agent not like 'control\\_%%'", "control": "and agent like 'control\\_%%'", "all": ""}[scope]
    rows = conn.execute(f"select outcome, stake, profit, clv from bets where status='graded' {cond}").fetchall()
    n = len(rows)
    staked = sum(float(r[1]) for r in rows)
    profit = sum(float(r[2]) for r in rows)
    clv_rows = [(float(r[3]), float(r[1])) for r in rows if r[3] is not None]
    simple = clv_mod.mean_with_bootstrap([c for c, _ in clv_rows])
    weighted = clv_mod.mean_with_bootstrap([c for c, _ in clv_rows], [w for _, w in clv_rows])
    out = {"graded": n, "wins": sum(r[0] == "win" for r in rows), "pushes": sum(r[0] == "push" for r in rows),
           "losses": sum(r[0] == "lose" for r in rows), "staked": staked, "profit": profit,
           "roi": (profit / staked) if staked else None, "bankroll": bankroll(conn),
           "open": conn.execute(f"select count(*) from bets where status='open' {cond}").fetchone()[0],
           "clv_simple": simple, "clv_weighted": weighted, "warnings": []}
    if n < 300:
        out["warnings"].append(f"only {n} graded bets: the Telegram gate needs 100 and real money 300 (config/gates.yaml); "
                               "profit on a small sample is mostly noise")
    if profit > 0 and simple["mean"] is not None and simple["mean"] < 0:
        out["warnings"].append("profit looks good but average CLV is NEGATIVE: treat the profit as luck")
    return out
