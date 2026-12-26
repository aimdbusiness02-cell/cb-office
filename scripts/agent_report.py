"""Value-add report: every agent measured against the market. Read-only, uses no quota.

    python scripts\\agent_report.py

Prints (1) one line per bettor: graded bets, ROI, average CLV with a 95% interval, a verdict;
(2) the desk's probability shifts vs the market on the same finished games (log loss);
(3) the project gate checklist. Small samples are labelled; nothing here switches an agent off by itself."""
import pathlib
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from office.betting import recorder, value_add as va  # noqa: E402
from office.core.config import ROOT, load_env  # noqa: E402
from office.core.db import connect  # noqa: E402

load_env()
cfg = yaml.safe_load((ROOT / "config" / "gates.yaml").read_text(encoding="utf-8"))


def pct(x):
    return "n/a" if x is None else f"{x:+.2%}"


with connect(autocommit=True) as c:
    rows = c.execute("select agent, status, stake, profit, clv from bets").fetchall()
    bets = [{"agent": r[0], "status": r[1], "stake": r[2], "profit": r[3], "clv": r[4]} for r in rows]
    print("=== bettors (CLV = closing-line value; ROI on a small sample is mostly noise) ===")
    if not bets:
        print("no bets yet")
    for t in va.agent_table(bets, cfg):
        k = t["clv"]
        print(f"{t['agent']:<24} placed {t['placed']:>3}  graded {t['graded']:>3}  staked {t['staked']:>8.2f}  "
              f"ROI {pct(t['roi']):>8}  CLV {pct(k['mean']):>8} (95% {pct(k['lo'])} to {pct(k['hi'])}, n={k['n']})")
        print(f"{'':<24} -> {t['verdict']}")
    # the desk: latest meeting per event, on finished games with a market probability
    m = c.execute(
        "select distinct on (m.event_id) m.outcome, m.p_market_home, m.p_final_home, e.home_score, e.away_score"
        " from meetings m join oa_events e on e.event_id=m.event_id"
        " where m.finished_at is not null and m.p_market_home is not null and m.p_final_home is not null"
        " order by m.event_id, m.started_at desc").fetchall()
    done = [r for r in m if r[3] is not None and r[4] is not None]
    counts: dict[str, int] = {}
    for r in m:
        counts[r[0]] = counts.get(r[0], 0) + 1
    print("\n=== desk (meetings, latest per game) ===")
    print("meetings:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none", f"| finished games: {len(done)}")
    shifted = [(float(r[1]), float(r[2]), r[3] > r[4]) for r in done if r[0] == "approved"]
    g = va.paired_gain(shifted)
    if g["gain"] is None:
        print("approved shifts on finished games: 0 (nothing to compare yet)")
    else:
        print(f"approved shifts on finished games: {g['n']}  log-loss gain vs market {g['gain']:+.4f}"
              + ("" if g["t"] is None else f" (t={g['t']:+.1f})"))
    print("desk verdict:", va.verdict_view(g, cfg))
    allp = [(float(r[2]), int(r[3] > r[4])) for r in done]
    cal = va.calibration_slope([p for p, _ in allp], [y for _, y in allp], cfg["calibration"]["min_n"])
    print("\n=== gate checklist (control bets excluded) ===")
    for name, ok, detail in va.gate_status(recorder.summary(c, "real"), cal, cfg):
        print(f"  [{'?' if ok is None else ('PASS' if ok else 'not yet')}] {name}: {detail}")
    s = recorder.summary(c, "real")
    for w in s["warnings"]:
        print("  warning:", w)
