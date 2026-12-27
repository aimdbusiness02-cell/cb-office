import datetime as dt

from office.jobs import watchdog as w

UTC = dt.timezone.utc
CFG = {"window_utc": {"start_hour": 14, "end_hour": 7}, "grace_minutes_after_window_start": 30, "max_tick_age_minutes": 20,
       "min_credits_remaining": 40, "max_pending_result_hours": 14}


def at(h, m=0):
    return dt.datetime(2026, 12, 27, h, m, tzinfo=UTC)


def test_window_wraps_midnight():
    assert w.in_window(at(14), CFG) and w.in_window(at(23), CFG) and w.in_window(at(0), CFG) and w.in_window(at(6, 59), CFG)
    assert not w.in_window(at(7), CFG) and not w.in_window(at(13, 59), CFG)
    assert w.minutes_into_window(at(15, 10), CFG) == 70 and w.minutes_into_window(at(2), CFG) == 12 * 60


def test_stale_tick_inside_the_window_is_a_problem_but_outside_it_is_not():
    p = w.evaluate(at(20), last_tick=at(19, 30), credits=300, pending_hours=[], cfg=CFG)
    assert len(p) == 1 and "30 min ago" in p[0]
    assert w.evaluate(at(10), last_tick=at(2), credits=300, pending_hours=[], cfg=CFG) == []      # timer is off at 10:00Z
    assert w.evaluate(at(20), last_tick=at(19, 55), credits=300, pending_hours=[], cfg=CFG) == []


def test_first_half_hour_of_the_window_is_not_judged():
    assert w.evaluate(at(14, 20), last_tick=at(6, 0), credits=300, pending_hours=[], cfg=CFG) == []
    assert w.evaluate(at(14, 40), last_tick=at(6, 0), credits=300, pending_hours=[], cfg=CFG) != []


def test_low_credits_stuck_results_and_no_heartbeat():
    p = w.evaluate(at(10), last_tick=None, credits=25, pending_hours=[3.0, 20.0], cfg=CFG)
    assert len(p) == 2 and any("25 provider credits" in x for x in p) and any("1 finished game" in x for x in p)
    assert any("ever been recorded" in x for x in w.evaluate(at(20), last_tick=None, credits=None, pending_hours=[], cfg=CFG))
