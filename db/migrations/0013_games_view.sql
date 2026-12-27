-- Game list for the odds-movement picker (owner only, same pattern as 0012): games from the last 3 days or still to come,
-- with how many snapshots hold odds for each. No prices.
create or replace view dash.v_games as
select e.event_id, e.home_team, e.away_team, e.commence_time, e.completed, e.home_score, e.away_score,
       (select count(distinct l.snapshot_id) from oa_lines l where l.event_id = e.event_id) as n_snapshots
from oa_events e
where e.commence_time > now() - interval '3 days'
order by e.commence_time;

create or replace view public.v_games as select * from dash.v_games where public.is_owner();
revoke all on dash.v_games from anon, authenticated, public;
revoke all on public.v_games from anon, authenticated, public;
grant select on public.v_games to authenticated;
