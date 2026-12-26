"""control_picks: one forced pick per game, so every game has an entry. A BASELINE, not a strategy.

For each game it looks at the six candidates (moneyline, spread and total, both sides each), takes the best price among
the shopping books for each at the consensus line, and picks the candidate whose price is closest to (or above) the
consensus fair price, i.e. the least bad deal on the board. It has no opinion about who wins. Because it must bet, its
expected CLV is still about minus the books' margin, though less negative than a coin flip's. Flat stake, named control_*
so it stays out of the gate numbers (see docs/DESK.md). Its value is a benchmark and a full scoreboard, not edge."""
from __future__ import annotations

import datetime as dt

from office.betting import oa_close, recorder
from office.betting.shopper import best_prices
from office.sports.nba import oa_parse

MARKETS = ("moneyline", "spread", "total")


def build_bet(event: dict, lines: list[dict], snapshot_at: dt.datetime, pcfg: dict, consensus_books: list[str],
              min_books: int) -> dict | None:
    cands = []
    for market in MARKETS:
        ref = oa_close.reference(lines, market, consensus_books, min_books)
        if ref is None:
            continue
        best = best_prices(lines, pcfg["shopping_books"], market, None if market == "moneyline" else ref["line"])
        for side, (price, book) in best.items():
            edge = price * ref["p"][side] - 1.0
            if edge <= float(pcfg["max_edge"]):                  # a price far above fair is more likely stale than real
                cands.append((edge, market, side, price, book, ref))
    if not cands:
        return None
    edge, market, side, price, book, ref = max(cands, key=lambda c: (c[0], c[1] == "moneyline"))
    p, line = ref["p"][side], ref["line"][side]
    where = "" if line is None else f", line {line:+g}"
    return {"game_date": oa_parse.game_date_et(event["commence_time"]), "home_team": event["home_team"],
            "away_team": event["away_team"], "tip_time": event["commence_time"], "market": market, "side": side,
            "line": line, "decimal_odds": price, "p_win": p, "p_lose": 1.0 - p, "model_id": pcfg["model_id"],
            "agent": pcfg["agent"], "event_id": event["event_id"], "odds_source": f"theoddsapi:{book}",
            "odds_snapshot_at": snapshot_at,
            "reasoning": (f"forced pick, no view on the game: least bad price of {len(cands)} candidates ({market}{where}), "
                          f"{price:.3f} at {book} vs fair p {p:.3f} = {edge:+.1%} expected return at the consensus price")}


def run(conn, now: dt.datetime, pcfg: dict, settle_cfg: dict, rules, starting_bankroll: float) -> dict:
    if not pcfg.get("enabled"):
        return {"placed": 0, "skipped": "disabled"}
    snap = conn.execute("select snapshot_id, fetched_at from oa_snapshots where fetched_at >= %s order by fetched_at desc limit 1",
                        (now - dt.timedelta(minutes=pcfg["max_snapshot_age_minutes"]),)).fetchone()
    if snap is None:
        return {"placed": 0, "skipped": "no fresh snapshot"}
    recorder.ensure_started(conn, starting_bankroll, now)
    earliest = now + dt.timedelta(minutes=pcfg["min_minutes_to_tip"])
    events = conn.execute(
        "select e.event_id, e.commence_time, e.home_team, e.away_team from oa_events e where e.commence_time >= %s"
        " and exists (select 1 from oa_lines l where l.snapshot_id=%s and l.event_id=e.event_id) order by e.commence_time",
        (earliest, snap[0])).fetchall()
    placed, reasons, by_market = 0, {}, {}
    for ev in events:
        event = {"event_id": ev[0], "commence_time": ev[1], "home_team": ev[2], "away_team": ev[3]}
        rows = conn.execute("select bookmaker, market, side, point, price_decimal from oa_lines where snapshot_id=%s and event_id=%s",
                            (snap[0], ev[0])).fetchall()
        lines = [{"bookmaker": r[0], "market": r[1], "side": r[2], "point": None if r[3] is None else float(r[3]),
                  "price_decimal": float(r[4])} for r in rows]
        bet = build_bet(event, lines, snap[1], pcfg, settle_cfg["consensus_books"], settle_cfg["min_books"])
        if bet is None:
            reasons["no consensus or price"] = reasons.get("no consensus or price", 0) + 1
            continue
        r = recorder.place_bet(conn, now=now, bet=bet, rules=rules, flat_stake=float(pcfg["flat_stake"]))
        if r["placed"]:
            placed += 1
            by_market[bet["market"]] = by_market.get(bet["market"], 0) + 1
        else:
            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    return {"placed": placed, "by_market": by_market, "skipped": reasons}
