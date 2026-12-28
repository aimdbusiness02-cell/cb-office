import datetime as dt

import pytest

from office.betting import sharp_shopper as sp

UTC = dt.timezone.utc
BOOKS = ["draftkings", "fanduel", "betmgm", "betrivers"]
PC = {"enabled": True, "agent": "bettor_sharp", "model_id": "sharp-v1", "shopping_books": BOOKS, "min_edge": 0.01, "max_edge": 0.08,
      "agents": {"moneyline": "bettor_sharp", "spread": "bettor_sharp_spread", "total": "bettor_sharp_total"}}
TIP = dt.datetime(2099, 1, 11, 0, 30, tzinfo=UTC)
EVENT = {"event_id": "ev1", "commence_time": TIP, "home_team": "Home FC", "away_team": "Away FC"}


def ml(book, ph, pa):
    return [{"bookmaker": book, "market": "moneyline", "side": "home", "point": None, "price_decimal": ph},
            {"bookmaker": book, "market": "moneyline", "side": "away", "point": None, "price_decimal": pa}]


def two(book, market, pt_home, ph, pa):
    sides = ("over", "under") if market == "total" else ("home", "away")
    pts = (pt_home, pt_home) if market == "total" else (pt_home, -pt_home)
    return [{"bookmaker": book, "market": market, "side": sides[0], "point": pts[0], "price_decimal": ph},
            {"bookmaker": book, "market": market, "side": sides[1], "point": pts[1], "price_decimal": pa}]


def test_bets_when_a_us_book_beats_pinnacles_fair_price():
    pin = ml("pinnacle", 1.90, 1.95)                     # fair home p = 1/1.9 / (1/1.9+1/1.95) = 0.5065
    us = ml("fanduel", 2.00, 1.80) + ml("draftkings", 1.92, 1.88)
    b = sp.build_bet(EVENT, us, pin, TIP, PC)
    assert b is not None and b["side"] == "home" and b["decimal_odds"] == 2.00 and b["odds_source"] == "theoddsapi:fanduel"
    assert b["agent"] == "bettor_sharp" and b["model_id"] == "sharp-v1"
    assert b["decimal_odds"] * b["p_win"] - 1.0 == pytest.approx(0.0130, abs=2e-4)
    assert b["p_win"] + b["p_lose"] == pytest.approx(1.0)
    assert "Pinnacle" in b["reasoning"] and "no view" in b["reasoning"]


def test_no_bet_without_pinnacle_or_without_edge_or_when_gap_is_suspicious():
    us = ml("fanduel", 1.95, 1.90)
    assert sp.build_bet(EVENT, us, [], TIP, PC) is None                              # no Pinnacle prices
    assert sp.build_bet(EVENT, us, ml("pinnacle", 1.95, 1.90), TIP, PC) is None      # same price: edge 0
    assert sp.build_bet(EVENT, ml("fanduel", 2.40, 1.90), ml("pinnacle", 1.90, 1.95), TIP, PC) is None   # +21%: stale or wrong
    assert sp.build_bet(EVENT, ml("pinnacle", 2.0, 1.8), ml("pinnacle", 1.90, 1.95), TIP, PC) is None    # only shopping books count


def test_a_us_book_cannot_be_the_reference_and_pinnacle_cannot_be_bet_at():
    pin = ml("pinnacle", 1.90, 1.95)
    b = sp.build_bet(EVENT, ml("fanduel", 2.00, 1.80) + ml("pinnacle", 2.20, 1.70), pin, TIP, PC)
    assert b is not None and b["odds_source"] == "theoddsapi:fanduel"


def test_spread_and_total_only_at_pinnacles_line():
    pin = two("pinnacle", "spread", -3.5, 1.91, 1.91)
    other_line = two("fanduel", "spread", -4.5, 2.30, 1.60)                      # different line: never compared
    assert sp.build_bet(EVENT, other_line, pin, TIP, PC, "spread") is None
    same_line = two("fanduel", "spread", -3.5, 2.05, 1.80)
    b = sp.build_bet(EVENT, same_line, pin, TIP, PC, "spread")
    assert b is not None and b["line"] == -3.5 and b["side"] == "home" and b["agent"] == "bettor_sharp_spread"
    tot = sp.build_bet(EVENT, two("fanduel", "total", 224.5, 2.05, 1.80), two("pinnacle", "total", 224.5, 1.91, 1.91), TIP, PC, "total")
    assert tot is not None and tot["side"] == "over" and tot["line"] == 224.5 and tot["agent"] == "bettor_sharp_total"
