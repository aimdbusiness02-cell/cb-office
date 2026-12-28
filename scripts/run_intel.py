"""Builds the intel sheet for ONE game and prints it. Nothing is stored. News only (the one verified source).

    python scripts\\run_intel.py --home "Los Angeles Lakers" --away "New York Knicks"          raw headlines, no LLM
    python scripts\\run_intel.py --home "Los Angeles Lakers" --away "New York Knicks" --llm    plus the news scout's summary (1 to 2 free LLM calls)
"""
import argparse
import datetime as dt
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from office.core.config import load_env  # noqa: E402
from office.intel import collect, sources  # noqa: E402
from office.intel import sheet as sh  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--home", required=True)
ap.add_argument("--away", required=True)
ap.add_argument("--llm", action="store_true")
a = ap.parse_args()
load_env()
cfg = sources.load()
now = dt.datetime.now(dt.timezone.utc)
game = {"event_id": "manual", "home": a.home, "away": a.away, "tip_utc": "unknown (manual run)"}
printed = lambda agent, dept, action, state, msg: print(f"[{agent}] {msg}")  # noqa: E731


def run(gw):
    return collect.collect_game(game, cfg, gw, now, emit=printed)


if a.llm:
    from office.core.db import connect  # noqa: E402
    from office.llm.gateway import Gateway  # noqa: E402
    from office.llm.store import PgStore  # noqa: E402
    with connect(autocommit=True) as c:
        sheet = run(Gateway(PgStore(c)))
else:
    sheet = run(None)
print()
print(sh.render(sheet))
