import datetime as dt
from dataclasses import dataclass

import numpy as np
import pytest

from office.model import market_signals as ms
from office.model import schedule_features as sf


@dataclass
class G:
    game_id: str
    date: dt.date
    season: str
    home: str
    away: str


D = dt.date(2025, 1, 10)


def g(i, d, home, away, season="2024-25"):
    return G(f"{i}", D + dt.timedelta(days=d), season, home, away)


def test_every_nickname_matches_exactly_one_team_and_names_vary():
    assert len(sf.TEAMS) == 30
    assert sf.team_key("Portland Trail Blazers") == sf.team_key("Portland Trailblazers") == "trailblazers"
    assert sf.team_key("LA Clippers") == "clippers" and sf.team_key("Los Angeles Lakers") == "lakers"
    assert sf.team_key("Philadelphia 76ers") == "76ers" and sf.team_key("Nowhere Dragons") is None
    assert sf.team_key("Charlotte Hornets") == "hornets" and sf.team_key("Brooklyn Nets") == "nets"
    assert all(sf.team_key(f"Some City {k}") == k for k in sf.TEAMS)


def test_distance_and_time_zone_facts():
    assert 3900 < sf.haversine_km("lakers", "knicks") < 4000
    assert sf.haversine_km("lakers", "clippers") == pytest.approx(0.0, abs=1e-6)
    assert sf.TEAMS["lakers"][3] - sf.TEAMS["knicks"][3] == -3


def test_features_for_a_known_sequence():
    games = [g(1, 0, "Los Angeles Lakers", "Utah Jazz"),            # Jazz travel to LA
             g(2, 1, "Denver Nuggets", "Utah Jazz"),                  # Jazz back-to-back, in Denver
             g(3, 3, "Denver Nuggets", "New York Knicks")]
    f, bad = sf.build_features(games)
    assert bad == []
    assert f["2"]["rest_diff"] == 3.0                                # Nuggets no game on file (capped at 4) minus Jazz 1 day
    assert f["2"]["load3_diff"] == 1.0                               # the visiting Jazz played in the last 3 days, Nuggets did not
    assert f["2"]["altitude"] == pytest.approx((1609 - 1288) / 1000)
    assert f["2"]["tz_diff"] == 1.0                                  # the Jazz came one hour east of LA; Nuggets did not travel
    assert f["2"]["travel_diff"] == pytest.approx(sf.haversine_km("lakers", "nuggets") / 1000)
    assert f["3"]["load3_diff"] == -1.0                              # Nuggets played 2 days earlier, Knicks no game on file


def test_a_later_game_never_changes_an_earlier_games_features():
    base = [g(i, i, "Boston Celtics" if i % 2 else "Miami Heat", "Chicago Bulls" if i % 3 else "Denver Nuggets") for i in range(20)]
    full, _ = sf.build_features(base)
    for cut in (5, 10, 15):
        part, _ = sf.build_features(base[:cut])
        for gm in base[:cut]:
            assert part[gm.game_id] == full[gm.game_id], f"game {gm.game_id} changed when later games were added"


def test_new_season_starts_fresh_and_unmatched_names_are_reported():
    games = [g(1, 0, "Boston Celtics", "Miami Heat", "2023-24"), g(2, 200, "Boston Celtics", "Miami Heat", "2024-25")]
    f, _ = sf.build_features(games)
    assert f["2"]["rest_diff"] == 0.0 and f["2"]["load7_diff"] == 0.0
    f, bad = sf.build_features([g(1, 0, "Boston Celtics", "Springfield Isotopes")])
    assert f == {} and bad == ["Springfield Isotopes"]


def test_the_test_finds_a_planted_signal_and_ignores_a_placebo():
    rng = np.random.default_rng(1)
    n = 6000
    teams = list(sf.TEAMS)
    recs = []
    for i in range(n):
        p = rng.uniform(0.3, 0.7)
        trav = rng.normal(0, 1)
        z = np.log(p / (1 - p)) + 0.25 * trav                      # the truth depends on travel beyond the market
        y = int(rng.uniform() < 1 / (1 + np.exp(-z)))
        recs.append({"id": str(i), "season": "s", "y": y, "p_market": p, "travel_diff": trav, "placebo": rng.normal()})
    t = {r["name"]: r for r in ms.coef_table(recs, ["travel_diff", "placebo"])}
    assert t["travel_diff"]["t"] > 5 and abs(t["placebo"]["t"]) < 3
    assert len(teams) == 30
