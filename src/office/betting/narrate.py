"""Office events for the betting floor, so the cat office shows what the agents really did (Phase 5).
Messages never hold prices: events.message is shown on the dashboard. Counts, teams, markets and reasons only."""
from __future__ import annotations

from office.core.events import emit


def _market(bet: dict) -> str:
    line = bet.get("line")
    suffix = "" if line is None else f" {line:+g}" if bet["market"] == "spread" else f" {line:g}"
    return f"{bet['market']} {bet['side']}{suffix}"


def placed_message(bet: dict, bet_id: int) -> str:
    return f"bet #{bet_id}: {_market(bet)} on {bet['away_team']} @ {bet['home_team']}"


def veto_message(bet: dict, reason: str) -> str:
    return f"vetoed {bet['agent']}: {_market(bet)} on {bet['away_team']} @ {bet['home_team']} ({reason[:100]})"


def graded_message(n: int, game_ref: str) -> str:
    parts = game_ref.split("|")
    game = f" on {parts[2]} @ {parts[1]}" if len(parts) == 3 else ""
    return f"graded {n} bet{'s' if n != 1 else ''}{game}"


def bet_placed(conn, bet: dict, bet_id: int) -> None:
    msg = placed_message(bet, bet_id)
    emit(conn, agent="bankroll_manager", department="finance", action="size_bet", state="sizing",
         target_type="bet", target_id=str(bet_id), message=f"sized bet #{bet_id}")
    emit(conn, agent=str(bet["agent"]), department="bettors", action="place_bet", state="sizing",
         target_type="bet", target_id=str(bet_id), message=msg)
    emit(conn, agent="bet_recorder", department="records", action="record_bet", state="working",
         target_type="bet", target_id=str(bet_id), message=f"recorded {msg}")


def risk_veto(conn, bet: dict, reason: str) -> None:
    emit(conn, agent="risk_officer", department="management", action="veto_bet", state="working",
         severity="warn", message=veto_message(bet, reason))


def bets_graded(conn, n: int, game_ref: str) -> None:
    if n > 0:
        emit(conn, agent="grader", department="records", action="grade_bets", state="working",
             target_type="game", target_id=game_ref[:80], message=graded_message(n, game_ref))
