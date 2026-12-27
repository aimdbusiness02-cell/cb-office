"""Risk officer: plain rules, no LLM. It can only say no or make a stake smaller, never bigger.

Applies to every real bettor (control_* bets bypass it: they are flat pipeline checks). The rules:
  1. kill switch: no new bets while the bankroll is below halt_below_fraction of the starting bankroll;
  2. never take both sides of the same market of the same game (the margin would be paid twice);
  3. total open stake on one game (all markets, all agents) is capped at max_game_fraction of the bankroll;
  4. total open stake overall is capped at max_open_fraction of the bankroll.
The per-bet and per-day caps stay in kelly.py. Numbers live in config/oddsapi.yaml (risk block)."""
from __future__ import annotations

import datetime as dt

from office.betting import kelly, narrate, recorder

REAL = "agent not like 'control\\_%%'"


def check(bet: dict, st: dict, cfg: dict, min_stake: float) -> dict:
    """st = {bankroll, start_bankroll, game_open, open_total, opposite_open}. Returns {ok, reason, max_stake}."""
    bank = st["bankroll"]
    if bank < float(cfg["halt_below_fraction"]) * st["start_bankroll"]:
        return {"ok": False, "reason": f"kill switch: bankroll {bank:.2f} is below "
                                       f"{float(cfg['halt_below_fraction']):.0%} of the start", "max_stake": 0.0}
    if st["opposite_open"]:
        return {"ok": False, "reason": "an open bet already holds the other side of this market", "max_stake": 0.0}
    room_game = float(cfg["max_game_fraction"]) * bank - st["game_open"]
    room_all = float(cfg["max_open_fraction"]) * bank - st["open_total"]
    room = min(room_game, room_all)
    if room < min_stake:
        which = "game" if room_game <= room_all else "total open"
        return {"ok": False, "reason": f"{which} exposure cap reached", "max_stake": 0.0}
    return {"ok": True, "reason": "ok", "max_stake": room}


def load_state(conn, bet: dict) -> dict:
    game_ref = f"{bet['game_date'].isoformat()}|{bet['home_team']}|{bet['away_team']}"
    other = recorder.OTHER[bet["side"]]
    game_open = conn.execute(f"select coalesce(sum(stake),0) from bets where game_ref=%s and status='open' and {REAL}",
                             (game_ref,)).fetchone()[0]
    open_total = conn.execute(f"select coalesce(sum(stake),0) from bets where status='open' and {REAL}").fetchone()[0]
    opp = conn.execute(f"select count(*) from bets where game_ref=%s and market=%s and side=%s and status='open' and {REAL}",
                       (game_ref, bet["market"], other)).fetchone()[0]
    start = conn.execute("select coalesce(sum(amount),0) from bankroll_ledger where kind='start'").fetchone()[0]
    return {"bankroll": recorder.bankroll(conn), "start_bankroll": float(start), "game_open": float(game_open),
            "open_total": float(open_total), "opposite_open": opp > 0}


def place_with_risk(conn, *, now: dt.datetime, bet: dict, rules: kelly.Rules, cfg: dict | None) -> dict:
    """The one door for real bettors. cfg None or disabled = no risk layer (tests only)."""
    if not cfg or not cfg.get("enabled", True):
        return recorder.place_bet(conn, now=now, bet=bet, rules=rules)
    v = check(bet, load_state(conn, bet), cfg, rules.min_stake)
    if not v["ok"]:
        narrate.risk_veto(conn, bet, v["reason"])
        return {"placed": False, "reason": "risk: " + v["reason"], "bet_id": None, "stake": 0.0}
    return recorder.place_bet(conn, now=now, bet=bet, rules=rules, max_stake=v["max_stake"])
