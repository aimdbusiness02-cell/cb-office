"""Office events for the betting floor: messages carry no prices; with a database, every placement emits events."""
import datetime as dt
import os
import re

import pytest

from office.betting import narrate
from office.core.config import load_env

BET = {"market": "spread", "side": "home", "line": -3.5, "decimal_odds": 1.9111, "agent": "bettor_shopper_spread",
       "home_team": "Knicks", "away_team": "Nets"}


def test_messages_hold_no_price():
    for m in (narrate.placed_message(BET, 7), narrate.veto_message(BET, "game exposure cap reached"),
              narrate.graded_message(2, "2026-12-27|Knicks|Nets")):
        assert "1.91" not in m and not re.search(r"\b\d\.\d{2}\b", m), m


def test_message_shapes():
    assert narrate.placed_message(BET, 7) == "bet #7: spread home -3.5 on Nets @ Knicks"
    assert narrate.graded_message(1, "2026-12-27|Knicks|Nets") == "graded 1 bet on Nets @ Knicks"
    ml = {**BET, "market": "moneyline", "line": None}
    assert narrate.placed_message(ml, 1) == "bet #1: moneyline home on Nets @ Knicks"


load_env()


@pytest.mark.skipif(not os.environ.get("SUPABASE_DB_URL"), reason="no database configured")
def test_placing_a_bet_writes_office_events():
    from office.betting import kelly, recorder
    from office.core.db import connect
    now = dt.datetime.now(dt.timezone.utc)
    with connect() as conn:
        try:
            recorder.ensure_started(conn, 10000.0, now)
            bet = {**BET, "game_date": now.date(), "tip_time": now + dt.timedelta(hours=3), "p_win": 0.55, "p_lose": 0.45,
                   "model_id": "test", "agent": "bettor_narrate_test"}
            r = recorder.place_bet(conn, now=now, bet=bet, rules=kelly.Rules(0.25, 0.02, 0.05, 10.0))
            assert r["placed"], r
            rows = conn.execute("select agent, department, state, message from events where target_type='bet' and target_id=%s"
                                " order by event_id", (str(r["bet_id"]),)).fetchall()
            assert [x[0] for x in rows] == ["bankroll_manager", "bettor_narrate_test", "bet_recorder"]
            assert [x[1] for x in rows] == ["finance", "bettors", "records"]
            assert all("1.91" not in (x[3] or "") for x in rows)
        finally:
            conn.rollback()
