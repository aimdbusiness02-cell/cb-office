"""Schedule-load features built ONLY from the schedule (dates, who hosted) and fixed facts about the 30 cities.
Pure: no database, no network. No data from NBA.com or any site with restrictive terms is used or needed.

Every feature for a game uses only games played on EARLIER dates (a leakage test checks this). Convention: every feature
is HOME minus AWAY or built so the sign is stated in its name; the coefficient on logit(win) says whether it matters
beyond the closing price (positive = helps the home team).

City facts are approximate (arena city centre; standard-time offsets from US Eastern; Phoenix has no daylight saving, so
its offset is approximate in summer). They only need to be right to within tens of kilometres and an hour."""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field

# nickname: (city, latitude, longitude, hours vs US Eastern in standard time, altitude in metres)
TEAMS = {
    "hawks": ("Atlanta", 33.76, -84.39, 0, 320), "celtics": ("Boston", 42.37, -71.06, 0, 6),
    "nets": ("Brooklyn", 40.68, -73.97, 0, 10), "hornets": ("Charlotte", 35.23, -80.84, 0, 220),
    "bulls": ("Chicago", 41.88, -87.67, -1, 180), "cavaliers": ("Cleveland", 41.50, -81.69, 0, 200),
    "mavericks": ("Dallas", 32.79, -96.81, -1, 130), "nuggets": ("Denver", 39.75, -105.01, -2, 1609),
    "pistons": ("Detroit", 42.34, -83.05, 0, 190), "warriors": ("San Francisco", 37.77, -122.39, -3, 5),
    "rockets": ("Houston", 29.75, -95.36, -1, 15), "pacers": ("Indianapolis", 39.76, -86.16, 0, 220),
    "clippers": ("Los Angeles", 34.04, -118.27, -3, 90), "lakers": ("Los Angeles", 34.04, -118.27, -3, 90),
    "grizzlies": ("Memphis", 35.14, -90.05, -1, 90), "heat": ("Miami", 25.78, -80.19, 0, 2),
    "bucks": ("Milwaukee", 43.04, -87.92, -1, 190), "timberwolves": ("Minneapolis", 44.98, -93.28, -1, 250),
    "pelicans": ("New Orleans", 29.95, -90.08, -1, 1), "knicks": ("New York", 40.75, -73.99, 0, 10),
    "thunder": ("Oklahoma City", 35.46, -97.52, -1, 360), "magic": ("Orlando", 28.54, -81.38, 0, 30),
    "76ers": ("Philadelphia", 39.90, -75.17, 0, 10), "suns": ("Phoenix", 33.45, -112.07, -2, 330),
    "trailblazers": ("Portland", 45.53, -122.67, -3, 15), "kings": ("Sacramento", 38.58, -121.50, -3, 10),
    "spurs": ("San Antonio", 29.43, -98.44, -1, 200), "raptors": ("Toronto", 43.64, -79.38, 0, 76),
    "jazz": ("Salt Lake City", 40.77, -111.90, -2, 1288), "wizards": ("Washington", 38.90, -77.02, 0, 5),
}
FEATURES = ["rest_diff", "load3_diff", "load7_diff", "travel_diff", "tz_diff", "altitude", "road_streak_diff"]
REST_CAP, ROAD_CAP = 4, 6


def team_key(name: str) -> str | None:
    """'Portland Trail Blazers' / 'Portland Trailblazers' -> 'trailblazers'. The longest matching nickname wins
    ('hornets' also ends in 'nets'); None when nothing matches."""
    n = "".join(ch for ch in name.lower() if ch.isalnum())
    hits = sorted((k for k in TEAMS if n.endswith(k)), key=len, reverse=True)
    return hits[0] if hits else None


def haversine_km(a: str, b: str) -> float:
    la1, lo1, la2, lo2 = (math.radians(x) for x in (TEAMS[a][1], TEAMS[a][2], TEAMS[b][1], TEAMS[b][2]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


@dataclass
class _State:
    season: str = ""
    last_date: dt.date | None = None
    last_venue: str | None = None
    dates: list = field(default_factory=list)
    road_streak: int = 0


def _view(s: _State, season: str) -> _State:
    return s if s.season == season else _State(season=season)       # a new season starts fresh (no carry-over)


def _team_view(s: _State, own: str, tonight: str, date: dt.date) -> dict:
    """Features of ONE team for tonight's game, from its state BEFORE tonight."""
    since = (date - s.last_date).days if s.last_date else None
    prior = s.last_venue if (since is not None and since <= 3 and s.last_venue) else own    # else assume it was at home
    return {"rest": REST_CAP if since is None else min(since, REST_CAP),
            "load3": sum(1 for d in s.dates if 1 <= (date - d).days <= 3),
            "load7": sum(1 for d in s.dates if 1 <= (date - d).days <= 7),
            "km": 0.0 if prior == tonight else haversine_km(prior, tonight),
            "tz": TEAMS[tonight][3] - TEAMS[prior][3],
            "road": min(s.road_streak, ROAD_CAP)}


def build_features(games) -> tuple[dict[str, dict], list[str]]:
    """games: objects with game_id, date, season, home, away (team names). Returns ({game_id: features}, unmatched names).
    Processes games in date order and only ever reads state from earlier dates."""
    unmatched = sorted({n for g in games for n in (g.home, g.away) if team_key(n) is None})
    if unmatched:
        return {}, unmatched
    state: dict[str, _State] = {}
    out: dict[str, dict] = {}
    order = sorted(games, key=lambda g: (g.date, g.game_id))
    i = 0
    while i < len(order):
        j = i
        while j < len(order) and order[j].date == order[i].date:    # all games of one date read state from BEFORE that date
            j += 1
        day = order[i:j]
        for g in day:
            h, a = team_key(g.home), team_key(g.away)
            sh, sa = _view(state.get(h, _State()), g.season), _view(state.get(a, _State()), g.season)
            fh, fa = _team_view(sh, h, h, g.date), _team_view(sa, a, h, g.date)
            out[g.game_id] = {
                "rest_diff": float(fh["rest"] - fa["rest"]),
                "load3_diff": float(fa["load3"] - fh["load3"]),          # positive: the AWAY team played more recently
                "load7_diff": float(fa["load7"] - fh["load7"]),
                "travel_diff": (fa["km"] - fh["km"]) / 1000.0,           # positive: the away team travelled farther (1000 km)
                "tz_diff": float(fa["tz"] - fh["tz"]),                   # positive: away team came farther EAST (hours)
                "altitude": max(0.0, TEAMS[h][4] - TEAMS[a][4]) / 1000.0,  # km of altitude the visitor is not used to
                "road_streak_diff": float(fh["road"] - fa["road"]),      # positive: the HOME team is more road-weary
            }
        for g in day:                                               # only now update the states
            for name, away in ((g.home, False), (g.away, True)):
                k = team_key(name)
                s = _view(state.get(k, _State()), g.season)
                s.last_date, s.last_venue = g.date, team_key(g.home)
                s.dates.append(g.date)
                s.road_streak = s.road_streak + 1 if away else 0
                state[k] = s
        i = j
    return out, []
