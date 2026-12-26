"""Totals test on OUR OWN data: does team scoring history predict the game total beyond the closing total line?
Read-only. Uses finished games and closing snapshots already in the database; costs no API quota.

    python scripts\\eval_totals_signal.py

Our history starts 2026-12-24, so this needs weeks of games before it can say anything: it prints how many games it has
and whether that is enough. A slope near 0 means the market already prices scoring pace (the expected result)."""
import datetime as dt
import pathlib
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from office.betting import oa_close  # noqa: E402
from office.core.config import ROOT, load_env  # noqa: E402
from office.core.db import connect  # noqa: E402
from office.model import totals_signal as ts  # noqa: E402
from office.sports.nba import oa_parse  # noqa: E402

MIN_FOR_VERDICT = 200
T_BAR = 2.5

load_env()
st = yaml.safe_load((ROOT / "config" / "oddsapi.yaml").read_text(encoding="utf-8"))["settle"]
with connect(autocommit=True) as c:
    ev = c.execute("select event_id, commence_time, home_team, away_team, home_score, away_score from oa_events"
                   " where completed and home_score is not null and away_score is not null order by commence_time").fetchall()
    games = [{"game_id": r[0], "date": oa_parse.game_date_et(r[1]), "home": r[2], "away": r[3], "home_score": r[4],
              "away_score": r[5], "tip": r[1]} for r in ev]
    feats = ts.build_features(games)
    recs = []
    for g in games:
        f = feats.get(g["game_id"])
        if f is None:
            continue
        snap = c.execute(
            "select s.snapshot_id from oa_snapshots s where s.fetched_at < %s and s.fetched_at >= %s and exists"
            " (select 1 from oa_lines l where l.snapshot_id=s.snapshot_id and l.event_id=%s) order by s.fetched_at desc limit 1",
            (g["tip"], g["tip"] - dt.timedelta(minutes=st["max_close_age_minutes"]), g["game_id"])).fetchone()
        if snap is None:
            continue
        rows = c.execute("select bookmaker, market, side, point, price_decimal from oa_lines where snapshot_id=%s and event_id=%s",
                         (snap[0], g["game_id"])).fetchall()
        lines = [{"bookmaker": r[0], "market": r[1], "side": r[2], "point": None if r[3] is None else float(r[3]),
                  "price_decimal": float(r[4])} for r in rows]
        ref = oa_close.reference(lines, "total", st["consensus_books"], st["min_books"])
        if ref is None:
            continue
        line = ref["line"]["over"]
        recs.append({"line": line, "total": float(g["home_score"] + g["away_score"]), "gap": f["exp_total"] - line,
                     "p_over": ref["p"]["over"]})
print(f"finished games on file: {len(games)} | with team history (>=5 earlier games each): {len(feats)} | "
      f"also with a closing total: {len(recs)}")
if len(recs) < 10:
    sys.exit("too few games to say anything yet. Come back when this number is in the hundreds.")
s = ts.summarize(recs)
print(f"\nclosing line vs actual total: mean (actual - line) = {s['mean_resid']:+.2f} pts (se {s['se_resid']:.2f})")
if "over_rate" in s:
    mp = "n/a" if s["market_p_over"] is None else f"{s['market_p_over']:.3f}"
    print(f"overs: {s['over_rate']:.3f} (se {s['over_rate_se']:.3f}) vs the market's average P(over) {mp}; pushes {s['pushes']}")
sl = s["slope"]
if sl["slope"] is None:
    print("slope: not enough spread to fit")
else:
    print(f"\nactual - line = a + b * (team-history expected total - line):  b = {sl['slope']:+.3f} (se {sl['se']:.3f}, t={sl['t']:+.1f}, n={sl['n']})")
    print("   b near 0: the market already prices scoring pace. b clearly above 0: history knows something the line does not.")
for t in s["terciles"]:
    print(f"   gap {t['gap_lo']:+.1f}..{t['gap_hi']:+.1f} (n={t['n']}): mean (actual - line) {t['mean_resid']:+.2f} (se {t['se']:.2f})")
print("\n== Verdict")
if len(recs) < MIN_FOR_VERDICT:
    print(f"   NOT ENOUGH DATA: {len(recs)} games, need about {MIN_FOR_VERDICT}. Treat everything above as noise.")
elif sl["t"] is not None and abs(sl["t"]) >= T_BAR:
    print("   VISIBLE: confirm on more data and on a second season before any use (no bet is made from this).")
else:
    print("   no evidence that team scoring history adds to the closing total.")
