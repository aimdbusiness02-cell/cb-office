-- Phase 4: the dashboard is for ONE signed-in owner. Nothing is readable by the public (anon) key any more.
-- How it works:
--  * app_owner holds the owner's Supabase user id (set with scripts/set_owner.py; the email is never stored in the repo).
--  * is_owner() is true only when the request's signed-in token belongs to that user (and, once require_mfa is on,
--    only when the session passed the authenticator-app step, aal2).
--  * The ten views from 0011 move to the private schema "dash"; the public views of the same names are thin wrappers
--    that return rows only when is_owner() is true. So even a second account that somehow signed up sees nothing.
--  * anon loses every grant; authenticated may only SELECT the wrapper views.
-- Rules that still hold: no raw prices from HoopsAPI ever; v_events messages never hold prices.

create table if not exists app_owner (
  user_id     uuid primary key,
  require_mfa boolean not null default false,
  set_at      timestamptz not null default now()
);
alter table app_owner enable row level security;
revoke all on app_owner from anon, authenticated, public;

create or replace function is_owner() returns boolean
language sql stable security definer set search_path = public, pg_temp as $$
  select exists (
    select 1
    from app_owner o
    where o.user_id::text = (nullif(current_setting('request.jwt.claims', true), '')::json ->> 'sub')
      and (not o.require_mfa
           or (nullif(current_setting('request.jwt.claims', true), '')::json ->> 'aal') = 'aal2')
  );
$$;
revoke all on function is_owner() from public;
grant execute on function is_owner() to anon, authenticated;

create schema if not exists dash;
revoke all on schema dash from public, anon, authenticated;

-- move the 0011 views into dash (once), then wrap them
do $$
declare v text;
begin
  foreach v in array array['v_bankroll','v_overview','v_agents','v_open_bets','v_recent_bets','v_bet_slip','v_budget',
                           'v_status','v_events','v_upcoming'] loop
    if to_regclass('dash.' || v) is null then
      execute format('alter view public.%I set schema dash', v);
    end if;
    execute format('create or replace view public.%I as select * from dash.%I where public.is_owner()', v, v);
    execute format('revoke all on public.%I from anon, authenticated, public', v);
    execute format('grant select on public.%I to authenticated', v);
  end loop;
end $$;

-- per-bookmaker price history of The Odds API lines for games from the last 3 days or still to come.
-- Our own snapshots only; HoopsAPI prices are never in here. Owner only.
create or replace view dash.v_odds_movement as
select e.event_id, e.home_team, e.away_team, e.commence_time,
       s.fetched_at, s.kind as snapshot_kind,
       l.bookmaker, l.market, l.side, l.point, l.price_decimal
from oa_lines l
join oa_snapshots s on s.snapshot_id = l.snapshot_id
join oa_events e on e.event_id = l.event_id
where e.commence_time > now() - interval '3 days';

create or replace view public.v_odds_movement as
select * from dash.v_odds_movement where public.is_owner();
revoke all on public.v_odds_movement from anon, authenticated, public;
grant select on public.v_odds_movement to authenticated;

revoke all on dash.v_odds_movement from anon, authenticated, public;
grant usage on schema public to authenticated;
