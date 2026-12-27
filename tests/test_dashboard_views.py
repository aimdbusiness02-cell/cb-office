"""Phase 4 safety tests: the dashboard is login-only. anon (the public key) reads nothing; a signed-in user who is not the
owner sees zero rows; only the owner sees data; nothing is writable. Need the real database."""
import json
import os
import uuid

import pytest

from office.core.config import load_env

load_env()
pytestmark = pytest.mark.skipif(not os.environ.get("SUPABASE_DB_URL"), reason="no database configured")

VIEWS = ["v_bankroll", "v_overview", "v_agents", "v_open_bets", "v_recent_bets", "v_bet_slip", "v_budget", "v_status",
         "v_events", "v_upcoming", "v_games"]
ALL_VIEWS = VIEWS + ["v_odds_movement"]
LOCKED = ["bets", "bankroll_ledger", "events", "fact_sheets", "oa_lines", "oa_snapshots", "oa_events", "hp_lines",
          "meetings", "meeting_notes", "llm_cache", "budget_ledger", "job_runs", "app_owner"]
# column names that must never appear in the ten overview views (raw prices, model prompts and notes, payloads)
FORBIDDEN = {"payload", "sheet", "content", "response", "prompt", "problems", "price_decimal", "odds_source", "bookmaker",
             "p_win", "p_lose", "p_lo", "p_hi", "close_odds_own", "close_odds_other", "close_line", "key_hash"}
FAKE = str(uuid.uuid4())


@pytest.fixture()
def conn():
    from office.core.db import connect
    c = connect()
    yield c
    c.rollback()
    c.close()


def run_as(conn, role, sql, sub=None, aal=None, owner=False, require_mfa=False):
    """Run sql as a database role, optionally with a fake signed-in token. Never commits."""
    import psycopg
    try:
        with conn.transaction():
            if owner:
                conn.execute("insert into app_owner(user_id, require_mfa) values (%s, %s)"
                             " on conflict (user_id) do update set require_mfa = excluded.require_mfa", (FAKE, require_mfa))
            conn.execute(f"set local role {role}")
            if sub:
                claims = {"sub": sub, **({"aal": aal} if aal else {})}
                conn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
            rows = conn.execute(sql).fetchall()
            conn.execute("reset role")
            raise _Rollback(rows)
    except _Rollback as r:
        return "ok", r.rows
    except psycopg.errors.InsufficientPrivilege:
        return "denied", None
    except psycopg.errors.Error as e:
        return "refused:" + type(e).__name__, None


class _Rollback(Exception):
    def __init__(self, rows):
        self.rows = rows


@pytest.mark.parametrize("view", ALL_VIEWS)
def test_anon_is_denied_every_view(conn, view):
    assert run_as(conn, "anon", f"select * from {view}")[0] == "denied"


@pytest.mark.parametrize("table", LOCKED)
def test_anon_and_signed_in_users_cannot_read_base_tables(conn, table):
    assert run_as(conn, "anon", f"select * from {table} limit 1")[0] == "denied"
    assert run_as(conn, "authenticated", f"select * from {table} limit 1", sub=FAKE)[0] == "denied"


def test_dash_schema_is_private(conn):
    assert run_as(conn, "anon", "select * from dash.v_bankroll")[0] == "denied"
    assert run_as(conn, "authenticated", "select * from dash.v_bankroll", sub=FAKE)[0] == "denied"


@pytest.mark.parametrize("view", ALL_VIEWS)
def test_a_signed_in_stranger_sees_zero_rows(conn, view):
    status, rows = run_as(conn, "authenticated", f"select * from {view}", sub=FAKE)
    assert status == "ok" and rows == []


@pytest.mark.parametrize("view", ALL_VIEWS)
def test_the_owner_can_read_every_view(conn, view):
    status, _ = run_as(conn, "authenticated", f"select * from {view}", sub=FAKE, aal="aal1", owner=True)
    assert status == "ok"


def test_owner_sees_the_bankroll_row(conn):
    status, rows = run_as(conn, "authenticated", "select count(*) from v_bankroll", sub=FAKE, owner=True)
    assert status == "ok" and rows[0][0] == 1


def test_mfa_gate_when_required(conn):
    q = "select count(*) from v_bankroll"
    assert run_as(conn, "authenticated", q, sub=FAKE, aal="aal1", owner=True, require_mfa=True)[1][0][0] == 0
    assert run_as(conn, "authenticated", q, sub=FAKE, aal="aal2", owner=True, require_mfa=True)[1][0][0] == 1


@pytest.mark.parametrize("sql", ["insert into v_open_bets(agent) values ('x')", "update v_open_bets set stake = 1",
                                 "delete from v_open_bets", "update v_agents set agent = 'x'", "delete from v_events",
                                 "update v_bankroll set bankroll = 1", "delete from v_odds_movement"])
def test_nobody_can_write_through_a_view(conn, sql):
    assert run_as(conn, "authenticated", sql, sub=FAKE, owner=True)[0] != "ok"
    assert run_as(conn, "anon", sql)[0] != "ok"


def test_no_forbidden_column_in_the_overview_views(conn):
    rows = conn.execute("select table_name, column_name from information_schema.columns where table_schema='public'"
                        " and table_name = any(%s)", (VIEWS,)).fetchall()
    assert rows, "views not found: has migration 0011/0012 been applied?"
    bad = [(t, c) for t, c in rows if c in FORBIDDEN]
    assert bad == [], f"an overview view exposes a forbidden column: {bad}"


def test_movement_view_has_no_hoopsapi_or_notes(conn):
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public'"
                                       " and table_name='v_odds_movement'").fetchall()}
    assert cols, "v_odds_movement not found"
    assert not cols & {"odds_source", "payload", "sheet", "prompt", "response", "key_hash"}
    src = conn.execute("select pg_get_viewdef('dash.v_odds_movement'::regclass)").fetchone()[0]
    assert "hp_" not in src, "the movement view must never read HoopsAPI tables"


def test_every_public_table_has_row_level_security(conn):
    rows = conn.execute("select c.relname from pg_class c join pg_namespace n on n.oid=c.relnamespace"
                        " where n.nspname='public' and c.relkind='r' and not c.relrowsecurity").fetchall()
    assert rows == [], f"tables without row level security: {[r[0] for r in rows]}"


def test_no_table_privilege_for_browser_roles(conn):
    rows = conn.execute("select n.nspname, c.relname from pg_class c join pg_namespace n on n.oid=c.relnamespace"
                        " where n.nspname in ('public','dash') and c.relkind='r'"
                        " and (has_table_privilege('anon', c.oid, 'select,insert,update,delete')"
                        "   or has_table_privilege('authenticated', c.oid, 'select,insert,update,delete'))").fetchall()
    assert rows == [], f"browser roles still have privileges on: {rows}"
