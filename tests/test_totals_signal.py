import datetime as dt

import numpy as np
import pytest

from office.model import totals_signal as ts

D0 = dt.date(2026, 12, 1)


def mk(i, day, home, away, hs, as_):
    return {"game_id": str(i), "date": D0 + dt.timedelta(days=day), "home": home, "away": away, "home_score": hs, "away_score": as_}


def schedule(n_days=40, seed=0):
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(10)]
    out, k = [], 0
    for d in range(n_days):
        perm = list(rng.permutation(teams))
        for a in range(0, 10, 2):
            k += 1
            out.append(mk(k, d, perm[a], perm[a + 1], int(rng.normal(110, 8)), int(rng.normal(110, 8))))
    return out


def test_features_need_history_and_never_look_ahead():
    games = schedule()
    full = ts.build_features(games)
    assert min(games, key=lambda g: g["date"])["game_id"] not in full          # first games: no history yet
    cut = [g for g in games if g["date"] <= D0 + dt.timedelta(days=20)]
    part = ts.build_features(cut)
    assert part                                                                 # some features exist by day 20
    for gid, f in part.items():
        assert f == full[gid], "adding later games changed an earlier game's feature"


def test_changing_a_later_score_cannot_change_an_earlier_feature():
    games = schedule()
    base = ts.build_features(games)
    altered = [dict(g) for g in games]
    last = max(altered, key=lambda g: g["date"])
    last["home_score"] += 50
    new = ts.build_features(altered)
    assert all(base[k] == new[k] for k in base if k != last["game_id"])
    assert base[last["game_id"]] == new[last["game_id"]]                        # the game's OWN score is not in its feature


def test_a_team_with_high_scoring_history_gets_a_higher_expected_total():
    games = []
    k = 0
    for d in range(12):
        for h, a, hs, as_ in (("Hi1", "Hi2", 125, 125), ("Lo1", "Lo2", 95, 95)):
            k += 1
            games.append(mk(k, d, h, a, hs, as_))
    k += 1
    games.append(mk(k, 13, "Hi1", "Lo1", 110, 110))
    games.append(mk(k + 1, 13, "Hi2", "Lo2", 110, 110))
    games.append(mk(k + 2, 14, "Hi1", "Hi2", 110, 110))
    games.append(mk(k + 3, 14, "Lo1", "Lo2", 110, 110))
    f = ts.build_features(games)
    assert f[str(k + 2)]["exp_total"] > f[str(k)]["exp_total"] > f[str(k + 3)]["exp_total"]


def test_ols_recovers_a_planted_slope_and_flags_none_for_noise():
    rng = np.random.default_rng(5)
    x = rng.normal(0, 3, 800)
    y = 0.4 * x + rng.normal(0, 12, 800)
    r = ts.ols(x, y)
    assert r["t"] > 3 and r["slope"] == pytest.approx(0.4, abs=0.2)
    r0 = ts.ols(x, rng.normal(0, 12, 800))
    assert abs(r0["t"]) < 3.5
    assert ts.ols([1.0] * 20, list(range(20)))["slope"] is None


def test_summarize_handles_pushes_and_small_samples():
    recs = [{"line": 220.5, "total": 225.0, "gap": 1.0, "p_over": 0.5}, {"line": 220.0, "total": 220.0, "gap": -1.0, "p_over": 0.5},
            {"line": 221.5, "total": 210.0, "gap": 0.2, "p_over": 0.5}]
    s = ts.summarize(recs)
    assert s["n"] == 3 and s["pushes"] == 1 and s["over_rate"] == 0.5 and s["terciles"] == []
