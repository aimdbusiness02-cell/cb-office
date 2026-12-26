import datetime as dt

from office.betting import picks

UTC = dt.timezone.utc
BOOKS = ["draftkings", "fanduel", "betmgm", "betrivers"]
PC = {"enabled": True, "agent": "control_picks", "model_id": "picks-v1", "shopping_books": BOOKS, "max_edge": 0.08,
      "flat_stake": 10, "min_minutes_to_tip": 30, "max_snapshot_age_minutes": 10}
TIP = dt.datetime(2099, 1, 11, 0, 30, tzinfo=UTC)
EVENT = {"event_id": "ev1", "commence_time": TIP, "home_team": "Home FC", "away_team": "Away FC"}


def pair(book, market, pa, pb, ta=None, tb=None):
    sa, sb = {"moneyline": ("home", "away"), "spread": ("home", "away"), "total": ("over", "under")}[market]
    return [{"bookmaker": book, "market": market, "side": sa, "point": ta, "price_decimal": pa},
            {"bookmaker": book, "market": market, "side": sb, "point": tb, "price_decimal": pb}]


def board(total_price=1.95):
    out = []
    for b in BOOKS[:3]:
        out += pair(b, "moneyline", 1.87, 1.95)
        out += pair(b, "spread", 1.91, 1.91, -3.5, 3.5)
        out += pair(b, "total", 1.91, 1.91, 236.5, 236.5)
    out = [x for x in out if not (x["bookmaker"] == "fanduel" and x["market"] == "total")]
    return out + pair("fanduel", "total", total_price, 1.87, 236.5, 236.5)


def test_picks_the_least_bad_price_across_the_three_markets():
    b = picks.build_bet(EVENT, board(2.05), TIP, PC, BOOKS, 2)
    assert b["market"] == "total" and b["side"] == "over" and b["line"] == 236.5 and b["decimal_odds"] == 2.05
    assert b["agent"] == "control_picks" and b["reasoning"].startswith("forced pick")


def test_always_returns_a_pick_even_when_every_price_is_below_fair():
    b = picks.build_bet(EVENT, board(1.91), TIP, PC, BOOKS, 2)
    assert b is not None
    assert b["decimal_odds"] * b["p_win"] - 1.0 < 0                        # a forced pick pays the margin: no edge claimed


def test_a_stale_looking_price_is_skipped_not_chased():
    b = picks.build_bet(EVENT, board(2.90), TIP, PC, BOOKS, 2)
    assert b is None or b["decimal_odds"] != 2.90


def test_no_consensus_means_no_pick():
    assert picks.build_bet(EVENT, pair("fanduel", "moneyline", 1.9, 1.9), TIP, PC, BOOKS, 2) is None
