"""Sharp shopper: a PRICE bettor that uses Pinnacle (from the HoopsAPI second feed) as the fair-price reference.

Pinnacle is the sharpest book we can see for free. Its de-vigged probability is taken as the fair probability, and the
bettor looks for the best price among the shopping books (The Odds API, US books) that beats it by min_edge. It claims no
knowledge of the game. Whether the edge is real is judged afterwards by CLV, like every agent, after 300 graded bets.

Cautions: the two feeds must be from the same moment (the matched snapshots are within snapshot_match_minutes), gaps above
max_edge are skipped (a stale price is more likely than a gift), spreads and totals are only compared AT Pinnacle's line,
and a real account at each book, its limits and its rules are not modelled."""
from __future__ import annotations

import datetime as dt

from office.betting import oa_close, risk
from office.betting.shopper import best_prices
from office.sports.nba import oa_parse

REF_BOOK = "pinnacle"


def build_bet(event: dict, oa_lines: list[dict], hoops_lines: list[dict], snapshot_at: dt.datetime, pcfg: dict,
              market: str = "moneyline") -> dict | None:
    """None when Pinnacle has no two-way price for the market, there is no price, or no edge inside [min_edge, max_edge]."""
    ref = oa_close.reference(hoops_lines, market, [REF_BOOK], 1)
    if ref is None:
        return None
    best = best_prices(oa_lines, pcfg["shopping_books"], market, None if market == "moneyline" else ref["line"])
    cands = [(price * ref["p"][side] - 1.0, side, price, book) for side, (price, book) in best.items()]
    if not cands:
        return None
    edge, side, price, book = max(cands)
    if edge < float(pcfg["min_edge"]) or edge > float(pcfg["max_edge"]):
        return None
    p = ref["p"][side]
    where = "" if ref["line"][side] is None else f", line {ref['line'][side]:+g}"
    return {"game_date": oa_parse.game_date_et(event["commence_time"]), "home_team": event["home_team"],
            "away_team": event["away_team"], "tip_time": event["commence_time"], "market": market, "side": side,
            "line": ref["line"][side], "decimal_odds": price, "p_win": p, "p_lose": 1.0 - p,
            "model_id": pcfg["model_id"], "agent": pcfg.get("agents", {}).get(market, pcfg["agent"]),
            "event_id": event["event_id"], "odds_source": f"theoddsapi:{book}", "odds_snapshot_at": snapshot_at,
            "reasoning": (f"price only, no view on the game ({market}{where}): best price {price:.3f} at {book} vs Pinnacle fair p "
                          f"{p:.3f} = {edge:+.1%} expected return at Pinnacle's price")}


def _hoops_for(conn, event: dict, as_of: dt.datetime, hcfg: dict) -> list[dict] | None:
    """The second feed's lines for this game from the snapshot taken at the same moment, or None."""
    snap = conn.execute(
        "select snapshot_id from hp_snapshots where abs(extract(epoch from (fetched_at - %s))) <= %s"
        " order by abs(extract(epoch from (fetched_at - %s))) limit 1", (as_of, hcfg["snapshot_match_minutes"] * 60, as_of)).fetchone()
    if not snap:
        return None
    g = conn.execute("select game_id from hp_games where home_team=%s and away_team=%s"
                     " and abs(extract(epoch from (start_time - %s))) <= %s",
                     (event["home_team"], event["away_team"], event["commence_time"], hcfg["start_match_minutes"] * 60)).fetchone()
    if not g:
        return None
    rows = conn.execute("select bookmaker, market, side, point, price_decimal from hp_lines"
                        " where snapshot_id=%s and game_id=%s and bookmaker=%s", (snap[0], g[0], REF_BOOK)).fetchall()
    return [{"bookmaker": r[0], "market": r[1], "side": r[2], "point": None if r[3] is None else float(r[3]),
             "price_decimal": float(r[4])} for r in rows]


def run(conn, now: dt.datetime, pcfg: dict, hcfg: dict, rules, starting_bankroll: float, risk_cfg: dict | None = None) -> dict:
    """Places sharp-shopper bets from the newest fresh Odds API snapshot, using the matching HoopsAPI snapshot."""
    from office.betting import recorder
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
        hoops_lines = _hoops_for(conn, event, snap[1], hcfg)
        if not hoops_lines:
            reasons["no Pinnacle prices"] = reasons.get("no Pinnacle prices", 0) + 1
            continue
        rows = conn.execute("select bookmaker, market, side, point, price_decimal from oa_lines where snapshot_id=%s and event_id=%s",
                            (snap[0], ev[0])).fetchall()
        lines = [{"bookmaker": r[0], "market": r[1], "side": r[2], "point": None if r[3] is None else float(r[3]),
                  "price_decimal": float(r[4])} for r in rows]
        for market in pcfg.get("markets", ["moneyline"]):
            bet = build_bet(event, lines, hoops_lines, snap[1], pcfg, market)
            if bet is None:
                reasons["no edge in range"] = reasons.get("no edge in range", 0) + 1
                continue
            r = risk.place_with_risk(conn, now=now, bet=bet, rules=rules, cfg=risk_cfg)
            if r["placed"]:
                placed += 1
                by_market[market] = by_market.get(market, 0) + 1
            else:
                reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    return {"placed": placed, "by_market": by_market, "skipped": reasons}
