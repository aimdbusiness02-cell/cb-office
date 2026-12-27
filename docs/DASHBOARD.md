# Dashboard data layer (Phase 4)

The dashboard is for ONE signed-in owner. The public (anon) key reads nothing. Migrations: `0011_dashboard_views.sql`
(the views), `0012_login_only.sql` (login-only, owner check, per-book odds movement), `0013_games_view.sql` (game list).

## Who can read what
- `anon` (the public key): no privilege on any table, view or the `dash` schema.
- A signed-in user who is not the owner: the views exist but return zero rows (`is_owner()` is false).
- The owner (`app_owner.user_id`, set with `scripts/set_owner.py`): reads the views below. Once `require_mfa` is on, only
  sessions that passed the authenticator-app step (aal2).
- Nobody can write through a view. Base tables stay RLS-locked with no policies.
- Supabase sign-ups must be OFF (Authentication settings); the owner user is created by hand in the dashboard.

| View | Shows |
|---|---|
| `v_bankroll` | current and starting paper bankroll |
| `v_overview` | per scope (`real`, `control`): graded, wins, pushes, losses, open bets, staked, profit, CLV n, mean, sd |
| `v_agents` | the same per bettor (leaderboard) |
| `v_open_bets`, `v_recent_bets`, `v_bet_slip` | our own bets and the agent's reasoning text on the latest 20 |
| `v_budget` | units used per provider, today and this month (caps come from `config/limits.yaml` at build time) |
| `v_status` | last tick, last snapshot, credits remaining, server time |
| `v_events` | the last 100 agent events (counts and reasons only) |
| `v_upcoming` | next games with the movement label (none, small, big, unknown) |
| `v_games` | games from the last 3 days and upcoming (id, teams, tip, score, snapshot count; no prices), for the movement picker |
| `v_odds_movement` | per game, per bookmaker, per snapshot: market, side, line, decimal price (The Odds API only, last 3 days and upcoming) |

## Safety rules (enforced by `tests/test_dashboard_views.py`)
- The ten overview views never carry raw bookmaker prices or notes (a column-name guard). `v_odds_movement` is the only
  view with per-book prices; it reads only `oa_*` tables, never HoopsAPI (a test checks the view text).
- HoopsAPI prices never reach the browser (its terms ban redistribution).
- Anything written into `events.message` must never contain prices.
- Display is personal and behind login only; never make `v_odds_movement` public (resale of raw odds is banned).
- Keys go only in `web/.env.local` (git-ignored), never in chat. The owner's email is never stored in the repo.
