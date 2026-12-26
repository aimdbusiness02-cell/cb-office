"""Totals test: does a team's own scoring history predict the game total BEYOND the closing total line? Pure.

Feature: exp_total = what the two teams' recent games say a game between them should total (points for + against, each
team's average over its last `window` games, shrunk toward the league average). gap = exp_total - closing_line.
Question: regress (actual total - closing line) on gap. If the market already prices scoring pace, the slope is about 0.
Every feature uses only games on EARLIER dates (a test checks it). Needs a few hundred games before it can say anything."""
from __future__ import annotations

import math
from collections import defaultdict, deque

import numpy as np


def build_features(games, *, window: int = 20, min_games: int = 5, shrink_k: float = 10.0) -> dict[str, dict]:
    """games: dicts {game_id, date, home, away, home_score, away_score}. Returns {game_id: {exp_total, n_home, n_away}} for
    games where both teams already have min_games earlier games. Same-date games all read state from before that date."""
    order = sorted(games, key=lambda g: (g["date"], g["game_id"]))
    hist: dict[str, deque] = defaultdict(lambda: deque(maxlen=window))
    league_sum, league_n = 0.0, 0
    out: dict[str, dict] = {}
    i = 0
    while i < len(order):
        j = i
        while j < len(order) and order[j]["date"] == order[i]["date"]:
            j += 1
        day = order[i:j]
        league = league_sum / league_n if league_n else None
        for g in day:
            hh, aa = hist[g["home"]], hist[g["away"]]
            if league is not None and len(hh) >= min_games and len(aa) >= min_games:
                def shrunk(h):
                    return (sum(h) + shrink_k * league) / (len(h) + shrink_k)
                out[g["game_id"]] = {"exp_total": (shrunk(hh) + shrunk(aa)) / 2.0, "n_home": len(hh), "n_away": len(aa)}
        for g in day:
            total = float(g["home_score"] + g["away_score"])
            hist[g["home"]].append(total)
            hist[g["away"]].append(total)
            league_sum += total
            league_n += 1
        i = j
    return out


def ols(x, y) -> dict:
    """y = a + b*x. Returns slope b with its standard error and t."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    n = len(x)
    if n < 10 or float(x.std()) == 0.0:
        return {"n": n, "slope": None, "se": None, "t": None, "intercept": None}
    xm, ym = x.mean(), y.mean()
    sxx = float(((x - xm) ** 2).sum())
    b = float(((x - xm) * (y - ym)).sum() / sxx)
    a = float(ym - b * xm)
    resid = y - (a + b * x)
    se = math.sqrt(float((resid ** 2).sum() / (n - 2)) / sxx)
    return {"n": n, "slope": b, "se": se, "t": b / se if se > 0 else None, "intercept": a}


def summarize(recs: list[dict]) -> dict:
    """recs: {line, total, gap, p_over (or None)}. Bias of the closing line, the slope on gap, and tercile means."""
    n = len(recs)
    resid = np.array([r["total"] - r["line"] for r in recs], dtype=float)
    gap = np.array([r["gap"] for r in recs], dtype=float)
    out = {"n": n, "mean_resid": float(resid.mean()) if n else None,
           "se_resid": float(resid.std(ddof=1) / math.sqrt(n)) if n > 1 else None, "slope": ols(gap, resid), "terciles": []}
    nonpush = [r for r in recs if r["total"] != r["line"]]
    if nonpush:
        over = np.array([1.0 if r["total"] > r["line"] else 0.0 for r in nonpush])
        out["over_rate"] = float(over.mean())
        out["over_rate_se"] = float(math.sqrt(over.mean() * (1 - over.mean()) / len(over)))
        ps = [r["p_over"] for r in nonpush if r.get("p_over") is not None]
        out["market_p_over"] = float(np.mean(ps)) if ps else None
        out["pushes"] = n - len(nonpush)
    if n >= 30:
        order = np.argsort(gap)
        for k in range(3):
            idx = order[k * n // 3:(k + 1) * n // 3]
            out["terciles"].append({"gap_lo": float(gap[idx].min()), "gap_hi": float(gap[idx].max()), "n": int(len(idx)),
                                    "mean_resid": float(resid[idx].mean()),
                                    "se": float(resid[idx].std(ddof=1) / math.sqrt(len(idx)))})
    return out
