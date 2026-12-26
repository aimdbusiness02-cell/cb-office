"""Value-add test (Phase 3 step 5). Pure functions: numbers in, numbers out. No database, no network.

Two questions per agent, both measured against doing nothing (the market):
  1. Bets: is average closing-line value above zero? (bootstrap interval, see clv.py)
  2. View agents only (the desk): is the shifted probability p_final better than the market's p_market on the SAME games,
     by log loss (paired differences)?
An agent is only judged after the minimum sample in config/gates.yaml; before that the verdict is 'not enough data'.
Nothing here switches an agent off by itself: it says so, a person edits the config."""
from __future__ import annotations

import math

import numpy as np

from office.betting import clv as clv_mod


def log_loss(p_home: float, home_won: bool, eps: float = 1e-9) -> float:
    p = min(max(p_home, eps), 1.0 - eps)
    return -math.log(p if home_won else 1.0 - p)


def paired_gain(rows: list[tuple[float, float, bool]]) -> dict:
    """rows = (p_market_home, p_final_home, home_won). gain = mean(loss_market - loss_final): positive = the desk helped.
    t is gain / standard error of the paired differences (None when it cannot be computed)."""
    d = np.array([log_loss(pm, w) - log_loss(pf, w) for pm, pf, w in rows], dtype=float)
    n = len(d)
    if n == 0:
        return {"n": 0, "gain": None, "se": None, "t": None}
    gain = float(d.mean())
    if n < 2 or float(d.std(ddof=1)) == 0.0:
        return {"n": n, "gain": gain, "se": None, "t": None}
    se = float(d.std(ddof=1) / math.sqrt(n))
    return {"n": n, "gain": gain, "se": se, "t": gain / se}


def calibration_slope(p: list[float], y: list[int], min_n: int = 100) -> dict:
    """Logistic recalibration y ~ a + b * logit(p). Perfect calibration: a = 0, b = 1. Returns b with a 95% interval."""
    n = len(p)
    if n < min_n:
        return {"n": n, "slope": None, "lo": None, "hi": None, "note": f"not enough data ({n} < {min_n})"}
    pp = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    x = np.log(pp / (1 - pp))
    yy = np.asarray(y, dtype=float)
    X = np.column_stack([np.ones(n), x])
    beta = np.array([0.0, 1.0])
    for _ in range(50):
        mu = 1.0 / (1.0 + np.exp(-X @ beta))
        W = mu * (1 - mu)
        H = X.T @ (X * W[:, None]) + 1e-9 * np.eye(2)
        step = np.linalg.solve(H, X.T @ (yy - mu))
        beta = beta + step
        if float(np.max(np.abs(step))) < 1e-9:
            break
    cov = np.linalg.inv(H)
    se = math.sqrt(float(cov[1, 1]))
    return {"n": n, "slope": float(beta[1]), "lo": float(beta[1] - 1.96 * se), "hi": float(beta[1] + 1.96 * se), "note": "ok"}


def verdict_bets(n_graded: int, clv: dict, cfg: dict) -> str:
    """keep / switch off (recommended) / not enough data, from average CLV. Judged only at agent_min_graded bets."""
    if n_graded < cfg["agent_min_graded"] or clv.get("mean") is None:
        return f"not enough data ({n_graded}/{cfg['agent_min_graded']} graded bets)"
    if clv["hi"] is not None and clv["hi"] < 0:
        return "SWITCH OFF recommended: average CLV is below zero and the interval excludes zero"
    if clv["mean"] > 0:
        return "keep: average CLV is positive" + (" (interval includes zero: not proven)" if clv["lo"] is not None and clv["lo"] <= 0 else "")
    return "keep watching: average CLV is not above zero, interval includes zero"


def verdict_view(gain: dict, cfg: dict) -> str:
    if gain["n"] < cfg["agent_min_predictions"] or gain["gain"] is None:
        return f"not enough data ({gain['n']}/{cfg['agent_min_predictions']} graded shifts)"
    if gain["gain"] <= 0:
        return "SWITCH OFF recommended: the shifted probability is not better than the market's"
    if gain["t"] is not None and gain["t"] < 2:
        return "keep watching: gain is positive but not distinguishable from noise (t < 2)"
    return "keep: the shifted probability beats the market on log loss"


def agent_table(bets: list[dict], cfg: dict) -> list[dict]:
    """bets = rows {agent, status, stake, profit, clv}. One summary line per agent (control_* shown separately)."""
    by: dict[str, list[dict]] = {}
    for b in bets:
        by.setdefault(b["agent"], []).append(b)
    out = []
    for agent, rows in sorted(by.items()):
        g = [r for r in rows if r["status"] == "graded"]
        staked = sum(float(r["stake"]) for r in g)
        profit = sum(float(r["profit"] or 0) for r in g)
        c = clv_mod.mean_with_bootstrap([float(r["clv"]) for r in g if r["clv"] is not None])
        out.append({"agent": agent, "control": agent.startswith("control_"), "placed": len(rows), "graded": len(g),
                    "staked": staked, "profit": profit, "roi": (profit / staked) if staked else None, "clv": c,
                    "verdict": "baseline / pipeline check, not judged" if agent.startswith("control_") else verdict_bets(len(g), c, cfg)})
    return out


def gate_status(real: dict, cal: dict, cfg: dict) -> list[tuple[str, bool | None, str]]:
    """(name, passed or None when unknown, detail). `real` is recorder.summary(scope='real'); cal from calibration_slope."""
    out = []
    n = real["graded"]
    out.append(("graded real bets (Telegram gate)", n >= cfg["gate_min_graded"], f"{n} of {cfg['gate_min_graded']}"))
    out.append(("graded real bets (real-money gate)", n >= cfg["real_money_min_graded"], f"{n} of {cfg['real_money_min_graded']}"))
    m = real["clv_simple"]
    if m["mean"] is None:
        out.append(("average CLV above zero", None, "no bets with CLV yet"))
    else:
        out.append(("average CLV above zero", m["mean"] > 0, f"mean {m['mean']:+.2%} (95% {m['lo']:+.2%} to {m['hi']:+.2%}, n={m['n']})"))
        out.append(("CLV lower bound above zero (advisory)", m["lo"] > 0, "stricter reading, not required until approved"))
    cc = cfg["calibration"]
    if cal["slope"] is None:
        out.append(("calibration slope", None, cal["note"]))
    else:
        ok = cc["slope_low"] <= cal["slope"] <= cc["slope_high"] and cal["lo"] <= 1.0 <= cal["hi"]
        out.append(("calibration slope", ok, f"{cal['slope']:.2f} (95% {cal['lo']:.2f} to {cal['hi']:.2f}, n={cal['n']})"))
    out.append(("no data-leakage test failures", None, "run: python -m pytest -q -k leak (must show no failures)"))
    return out
