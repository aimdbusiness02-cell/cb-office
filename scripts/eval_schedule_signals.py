"""Signal lab, batch 1: does schedule load (rest, recent games, travel, time zones, altitude, road streak) predict
results BEYOND the closing price? Reads only the CC BY 4.0 CSV (Edward Glush / Bet Better, Mendeley Data 5mygfmbjsj).
Features come from schedule dates and fixed city facts only: no restricted data source is touched. No database, no network.

    python scripts\\eval_schedule_signals.py [path-to-csv]

Same test as eval_market_signals.py: logit(win) ~ a + b*logit(market) + c*feature, on the evaluation seasons, plus an
out-of-sample check, plus a placebo (the travel feature shuffled within each season) that must stay within noise.
Seven features are tested at once, so the bar for 'visible' is |t| >= 3.0."""
import datetime as dt
import json
import pathlib
import sys

import numpy as np
import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from office.core.config import ROOT  # noqa: E402
from office.model import market_signals as ms  # noqa: E402
from office.model import schedule_features as sf  # noqa: E402
from office.sports.nba import market_csv  # noqa: E402

T_BAR = 3.0


def main():
    cfg = yaml.safe_load(open(ROOT / "config" / "model.yaml"))
    me, sg = cfg["market_eval"], cfg["market_signals"]
    path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / me["csv"]
    games, problems = market_csv.load(path)
    games = [g for g in games if g.n_books >= me["min_books"]]
    print(f"== File: {path.name}   games kept: {len(games)}   dropped rows: {len(problems)}")
    feats, unmatched = sf.build_features(games)
    if unmatched:
        sys.exit(f"cannot match these team names to the 30 nicknames (tell Claude): {unmatched}")
    tune_ids = {g.game_id for g in games if g.season in me["tune_seasons"]}
    recs = []
    for g in games:
        f = feats[g.game_id]
        recs.append({"id": g.game_id, "season": g.season, "y": g.home_won, "p_market": g.p_market, **f, "placebo": 0.0})
    rng = np.random.default_rng(sg["placebo_seed"])
    for season in {r["season"] for r in recs}:
        idx = [i for i, r in enumerate(recs) if r["season"] == season]
        v = np.array([recs[i]["travel_diff"] for i in idx])
        rng.shuffle(v)
        for i, x in zip(idx, v):
            recs[i]["placebo"] = float(x)
    later = [r for r in recs if r["id"] not in tune_ids]
    names = sf.FEATURES + ["placebo"]
    print(f"   evaluation seasons: {len(later)} games (tune seasons {me['tune_seasons']} are not used to judge)")

    print("\n== Sanity check of the features (evaluation seasons): mean, standard deviation, share of games where non-zero")
    for n in sf.FEATURES:
        v = np.array([r[n] for r in later])
        print(f"   {n:18} mean {v.mean():+.3f}  sd {v.std():.3f}  non-zero {np.mean(v != 0):.0%}")
    big = [r for r in later if r["altitude"] > 0.5]
    print(f"   games with a visitor at altitude (Denver or Utah at home): {len(big)}")

    print(f"\n== Does any feature add to the closing price?  logit(win) ~ a + b*logit(market) + sum c*feature   (n={len(later)})")
    table = ms.coef_table(later, names)
    for row in table:
        flag = "   <-- visible" if row["name"] in names and abs(row["t"]) >= T_BAR else ""
        print(f"   {row['name']:18} {row['coef']:+.4f}  (se {row['se']:.4f}, t={row['t']:+.1f}){flag}")
    print(f"   |t| below {T_BAR} = within noise. Positive coefficient = helps the HOME team beyond the price. "
          "The placebo must stay within noise.")

    print(f"\n== Out-of-sample: fit on {me['blend_fit_seasons']}, test on {me['test_seasons']}")
    oos = ms.out_of_sample(later, names, me["blend_fit_seasons"], me["test_seasons"])
    if oos:
        g = oos["gain_vs_recalibrated_market"]
        print(f"   fit n={oos['n_fit']}, test n={oos['n_test']};  log loss: recalibrated market {oos['ll_market_recalibrated']:.4f}, "
              f"with features {oos['ll_with_features']:.4f}")
        print(f"   gain from features {g['gain']:+.4f} (se {g['se']:.4f}, t={g['t']:+.1f})   positive would mean they help")
    else:
        print("   not enough games in the configured seasons")

    print("\n== Verdict")
    for row in table:
        if row["name"] in sf.FEATURES:
            print(f"   {row['name']:18} " + ("VISIBLE beyond the closing price: confirm on more data before any use"
                                              if abs(row["t"]) >= T_BAR else "no evidence it adds to the closing price"))
    pl = next(r for r in table if r["name"] == "placebo")
    print("   placebo            " + ("WARNING: placebo looks significant, do not trust any result above" if abs(pl["t"]) >= T_BAR else "within noise, as it should be"))
    print("   Note: this tests against the CLOSING price. City facts (coordinates, time zones, altitude) are approximate.")
    out = ROOT / "data" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"schedule_signals_{dt.date.today()}.json"
    f.write_text(json.dumps({"coefficients": table, "out_of_sample": oos}, indent=2, default=float))
    print(f"\nreport written: {f}")


if __name__ == "__main__":
    main()
