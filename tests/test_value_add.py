import numpy as np
import pytest

from office.betting import value_add as va

CFG = {"agent_min_graded": 300, "agent_min_predictions": 300, "gate_min_graded": 100, "real_money_min_graded": 300,
       "calibration": {"min_n": 100, "slope_low": 0.8, "slope_high": 1.2}}


def test_log_loss_basics():
    assert va.log_loss(0.5, True) == pytest.approx(0.6931, abs=1e-4)
    assert va.log_loss(0.9, True) < va.log_loss(0.6, True) < va.log_loss(0.3, True)
    assert np.isfinite(va.log_loss(0.0, True)) and np.isfinite(va.log_loss(1.0, False))   # clipped, never infinite


def test_paired_gain_sign_and_empty():
    good = [(0.5, 0.6, True)] * 5 + [(0.5, 0.4, False)] * 5          # the shift moved toward what happened
    bad = [(0.5, 0.6, False)] * 5 + [(0.5, 0.4, True)] * 5
    assert va.paired_gain(good)["gain"] > 0 > va.paired_gain(bad)["gain"]
    assert va.paired_gain([]) == {"n": 0, "gain": None, "se": None, "t": None}
    assert va.paired_gain([(0.5, 0.5, True)] * 4)["t"] is None       # identical probabilities: no spread, no t


def test_calibration_slope_recovers_one_for_calibrated_and_below_one_for_overconfident():
    rng = np.random.default_rng(3)
    p = rng.uniform(0.2, 0.8, 4000)
    y = (rng.uniform(size=4000) < p).astype(int)
    s = va.calibration_slope(list(p), list(y))
    assert s["lo"] < 1.0 < s["hi"] and 0.8 < s["slope"] < 1.2
    sharp = 1 / (1 + np.exp(-2.0 * np.log(p / (1 - p))))                # stated probabilities twice as extreme as truth
    s2 = va.calibration_slope(list(sharp), list(y))
    assert s2["slope"] < 0.7 and s2["hi"] < 1.0


def test_calibration_slope_small_sample_is_reported_not_guessed():
    s = va.calibration_slope([0.5] * 10, [1, 0] * 5)
    assert s["slope"] is None and "not enough data" in s["note"]


def test_verdicts():
    wide = {"mean": 0.01, "lo": -0.02, "hi": 0.04, "n": 400}
    assert "not enough data" in va.verdict_bets(50, wide, CFG)
    assert "interval includes zero" in va.verdict_bets(400, wide, CFG)
    assert "SWITCH OFF" in va.verdict_bets(400, {"mean": -0.05, "lo": -0.08, "hi": -0.02, "n": 400}, CFG)
    assert "keep watching" in va.verdict_bets(400, {"mean": -0.01, "lo": -0.04, "hi": 0.02, "n": 400}, CFG)
    assert "not enough data" in va.verdict_view({"n": 10, "gain": 0.01, "se": 0.1, "t": 0.1}, CFG)
    assert "SWITCH OFF" in va.verdict_view({"n": 400, "gain": -0.001, "se": 0.001, "t": -1.0}, CFG)
    assert "noise" in va.verdict_view({"n": 400, "gain": 0.002, "se": 0.002, "t": 1.0}, CFG)
    assert va.verdict_view({"n": 400, "gain": 0.01, "se": 0.002, "t": 5.0}, CFG).startswith("keep:")


def test_agent_table_separates_control_and_counts_only_graded():
    bets = [{"agent": "bettor_shopper", "status": "graded", "stake": 100, "profit": 50, "clv": 0.02},
            {"agent": "bettor_shopper", "status": "open", "stake": 100, "profit": None, "clv": None},
            {"agent": "control_coin", "status": "graded", "stake": 10, "profit": -10, "clv": -0.05}]
    t = {r["agent"]: r for r in va.agent_table(bets, CFG)}
    assert t["bettor_shopper"]["placed"] == 2 and t["bettor_shopper"]["graded"] == 1 and t["bettor_shopper"]["roi"] == 0.5
    assert t["control_coin"]["control"] and "not judged" in t["control_coin"]["verdict"]


def test_gate_status_flags_profit_without_clv_and_unknowns():
    real = {"graded": 5, "clv_simple": {"mean": None, "lo": None, "hi": None, "n": 0}}
    g = {n: ok for n, ok, _ in va.gate_status(real, {"slope": None, "note": "not enough data", "n": 0}, CFG)}
    assert g["graded real bets (Telegram gate)"] is False and g["average CLV above zero"] is None and g["calibration slope"] is None
    real = {"graded": 400, "clv_simple": {"mean": 0.01, "lo": -0.01, "hi": 0.03, "n": 400}}
    g = {n: ok for n, ok, _ in va.gate_status(real, {"slope": 1.0, "lo": 0.9, "hi": 1.1, "n": 400}, CFG)}
    assert g["graded real bets (Telegram gate)"] and g["graded real bets (real-money gate)"] and g["average CLV above zero"] and g["CLV lower bound above zero (advisory)"] is False
    assert g["calibration slope"] is True
