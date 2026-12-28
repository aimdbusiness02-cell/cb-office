"""Does GDELT (open news index, terms: free for any use with a citation) return useful NBA headlines for a team?

  python scripts/probe_gdelt.py                  # default teams
  python scripts/probe_gdelt.py "Boston Celtics"

Read-only. Prints per team: how many articles in the last 24 h, how many different sites, and the 5 newest headlines
with the site name. Waits 12 seconds between calls (GDELT asks users to go easy). Nothing is saved to disk or the database.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

TEAMS = ["Los Angeles Lakers", "New York Knicks", "Boston Celtics"]


def ask(team: str) -> None:
    q = f'"{team}" (injury OR injured OR out OR questionable OR lineup OR starting) sourcelang:english'
    params = {"query": q, "mode": "artlist", "format": "json", "maxrecords": "50", "timespan": "24h", "sort": "datedesc"}
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "cb-office-probe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            raw = r.read().decode("utf-8", "replace")
        arts = json.loads(raw).get("articles", []) if raw.strip().startswith("{") else []
        if not arts:
            print(f"{team}: 0 articles (reply began: {raw[:80]!r})")
            return
        sites = {a.get("domain", "?") for a in arts}
        print(f"{team}: {len(arts)} articles, {len(sites)} sites")
        for a in arts[:5]:
            print(f"   {a.get('seendate', '')[:13]}  {a.get('domain', '?'):28.28}  {a.get('title', '')[:90]}")
    except urllib.error.HTTPError as e:
        print(f"{team}: HTTP {e.code}" + (f" (retry-after {e.headers.get('Retry-After')})" if e.headers.get("Retry-After") else ""))
    except Exception as e:  # noqa: BLE001
        print(f"{team}: failed ({type(e).__name__})")


def main() -> None:
    teams = sys.argv[1:] or TEAMS
    for i, t in enumerate(teams):
        if i:
            time.sleep(12)
        ask(t)


if __name__ == "__main__":
    main()
