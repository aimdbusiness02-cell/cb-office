-- Phase 4: the ONLY things the browser (Supabase "anon" role) may read. Plain views with safe columns.
-- Rules: no raw odds lines, no fact sheets, no LLM prompts or notes, no keys. The base tables stay RLS-locked with no
-- policies; on top of that the anon and authenticated roles lose every table privilege, so a future mistake cannot
-- expose one. Views run with the owner's rights (that is how they read RLS-locked tables), so they are granted SELECT
-- only: no insert, update or delete can pass through them.
-- Anything written into events.message must never contain prices (v_events shows it publicly).

do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then create role authenticated nologin; end if;
end $$;

revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;

create or replace view v_bankroll as
select coalesce(sum(amount), 0)::numeric(14,2) as bankroll,
       coalesce(sum(amount) filter (where kind = 'start'), 0)::numeric(14,2) as start_bankroll
from bankroll_ledger;

-- one row per scope: 'real' = every agent except control_* (what the gates use), 'control' = control_* only
create or replace view v_overview as
select s.scope,
       count(b.*) filter (where b.status = 'graded') as graded,
       count(b.*) filter (where b.outcome = 'win') as wins,
       count(b.*) filter (where b.outcome = 'push') as pushes,
       count(b.*) filter (where b.outcome = 'lose') as losses,
       count(b.*) filter (where b.status = 'open') as open_bets,
       coalesce(sum(b.stake) filter (where b.status = 'graded'), 0)::numeric(14,2) as staked,
       coalesce(sum(b.profit) filter (where b.status = 'graded'), 0)::numeric(14,2) as profit,
       count(b.clv) filter (where b.status = 'graded') as clv_n,
       avg(b.clv) filter (where b.status = 'graded') as clv_mean,
       stddev_samp(b.clv) filter (where b.status = 'graded') as clv_sd
from (values ('real'), ('control')) as s(scope)
left join bets b on (s.scope = 'control') = (b.agent like 'control\_%')
group by s.scope;

create or replace view v_agents as
select agent,
       (agent like 'control\_%') as is_control,
       count(*) as placed,
       count(*) filter (where status = 'open') as open_bets,
       count(*) filter (where status = 'graded') as graded,
       coalesce(sum(stake) filter (where status = 'graded'), 0)::numeric(14,2) as staked,
       coalesce(sum(profit) filter (where status = 'graded'), 0)::numeric(14,2) as profit,
       count(clv) filter (where status = 'graded') as clv_n,
       avg(clv) filter (where status = 'graded') as clv_mean,
       stddev_samp(clv) filter (where status = 'graded') as clv_sd,
       max(placed_at) as last_bet_at
from bets
group by agent;

create or replace view v_open_bets as
select bet_id, agent, home_team, away_team, tip_time, market, side, line, decimal_odds, stake, placed_at
from bets
where status = 'open'
order by tip_time, bet_id;

create or replace view v_recent_bets as
select bet_id, placed_at, agent, home_team, away_team, tip_time, market, side, line, decimal_odds, stake,
       status, outcome, profit, clv, home_score, away_score
from bets
order by placed_at desc, bet_id desc
limit 100;

-- the latest bet slips, with the agent's own reasoning text (truncated)
create or replace view v_bet_slip as
select bet_id, placed_at, agent, home_team, away_team, tip_time, market, side, line, decimal_odds, stake,
       left(coalesce(reasoning, ''), 400) as reasoning
from bets
order by placed_at desc, bet_id desc
limit 20;

-- API budget meters: units used per provider, today (UTC) and this month (UTC). Caps are shown by the front end from
-- config/limits.yaml, never from here.
create or replace view v_budget as
select provider,
       coalesce(sum(units) filter (where day = (now() at time zone 'utc')::date), 0) as used_today,
       coalesce(sum(calls) filter (where day = (now() at time zone 'utc')::date), 0) as calls_today,
       coalesce(sum(units) filter (where day >= date_trunc('month', now() at time zone 'utc')::date), 0) as used_month
from budget_daily
group by provider;

create or replace view v_status as
select (select max(finished_at) from job_runs where job = 'tick') as last_tick_at,
       (select fetched_at from oa_snapshots order by fetched_at desc limit 1) as last_snapshot_at,
       (select kind from oa_snapshots order by fetched_at desc limit 1) as last_snapshot_kind,
       (select credits_remaining from oa_snapshots where credits_remaining is not null order by fetched_at desc limit 1) as credits_remaining,
       now() as server_time;

-- the activity feed: what the agents really did. Messages hold counts and reasons only (see the rule at the top).
create or replace view v_events as
select event_id, ts, agent, department, action, state, severity, left(coalesce(message, ''), 200) as message
from events
order by ts desc, event_id desc
limit 100;

-- next games with the movement flag from the latest fact sheet (a label only: none, small, big, unknown; no prices)
create or replace view v_upcoming as
select e.home_team, e.away_team, e.commence_time,
       (select f.flag from fact_sheets f where f.event_id = e.event_id order by f.built_at desc limit 1) as movement_flag
from oa_events e
where not e.completed and e.commence_time > now() - interval '3 hours'
order by e.commence_time
limit 30;

revoke all on v_bankroll, v_overview, v_agents, v_open_bets, v_recent_bets, v_bet_slip, v_budget, v_status, v_events, v_upcoming
  from anon, authenticated, public;
grant select on v_bankroll, v_overview, v_agents, v_open_bets, v_recent_bets, v_bet_slip, v_budget, v_status, v_events, v_upcoming
  to anon;
grant usage on schema public to anon;
