import type { Dash, Row, Source } from "./data";

// Fake numbers for ?mock=1, to preview the layout without logging in. Clearly marked as MOCK on screen.
const now = Date.now();
const iso = (minAgo: number): string => new Date(now - minAgo * 60000).toISOString();
const tip = (hFromNow: number): string => new Date(now + hFromNow * 3600000).toISOString();

const dash: Dash = {
  bankroll: { bankroll: "10013.80", start_bankroll: "10000.00" },
  overview: [
    { scope: "real", graded: 0, wins: 0, pushes: 0, losses: 0, open_bets: 0, staked: "0", profit: "0", clv_n: 0, clv_mean: null, clv_sd: null },
    { scope: "control", graded: 5, wins: 3, pushes: 0, losses: 2, open_bets: 8, staked: "50", profit: "13.80", clv_n: 5, clv_mean: "-0.0410", clv_sd: "0.02" },
  ],
  agents: [{ agent: "control_coin", is_control: true, placed: 13, open_bets: 8, graded: 5, staked: "50", profit: "13.80", clv_n: 5, clv_mean: "-0.0410", clv_sd: "0.02", last_bet_at: iso(120) }],
  open: [{ bet_id: 1, agent: "control_coin", home_team: "MOCK Lakers", away_team: "MOCK Knicks", tip_time: tip(3), market: "moneyline", side: "home", line: null, decimal_odds: "1.91", stake: "10", placed_at: iso(200) }],
  recent: [{ bet_id: 1, placed_at: iso(200), agent: "control_coin", home_team: "MOCK Lakers", away_team: "MOCK Knicks", tip_time: tip(3), market: "moneyline", side: "home", line: null, decimal_odds: "1.91", stake: "10", status: "open", outcome: null, profit: null, clv: null, home_score: null, away_score: null }],
  slip: [{ bet_id: 1, placed_at: iso(200), agent: "control_coin", home_team: "MOCK Lakers", away_team: "MOCK Knicks", tip_time: tip(3), market: "moneyline", side: "home", line: null, decimal_odds: "1.91", stake: "10", reasoning: "Mock slip. Control bet: flat stake, pipeline check only." }],
  budget: [{ provider: "the_odds_api", used_today: 9, calls_today: 3, used_month: 48 }, { provider: "hoopsapi", used_today: 3, calls_today: 3, used_month: 11 }],
  status: { last_tick_at: iso(2), last_snapshot_at: iso(240), last_snapshot_kind: "morning", credits_remaining: 448, server_time: iso(0) },
  events: [{ event_id: 1, ts: iso(2), agent: "tick", department: "management", action: "tick", state: "done", severity: "info", message: "Mock event: nothing due." }],
  upcoming: [{ home_team: "MOCK Lakers", away_team: "MOCK Knicks", commence_time: tip(3), movement_flag: "small" }],
  games: [{ event_id: "mock1", home_team: "MOCK Lakers", away_team: "MOCK Knicks", commence_time: tip(3), completed: false, home_score: null, away_score: null, n_snapshots: 3 }],
};

function movement(): Row[] {
  const rows: Row[] = [];
  const books: [string, number][] = [["mockbook_a", 1.9], ["mockbook_b", 1.95], ["mockbook_c", 1.88]];
  [[600, "morning"], [300, "adhoc"], [8, "closing"]].forEach(([m, kind], k) => {
    for (const [b, base] of books) {
      for (const side of ["home", "away"]) {
        const p = side === "home" ? base - 0.02 * k : 1.95 - base + 1.95 + 0.02 * k;
        rows.push({ event_id: "mock1", home_team: "MOCK Lakers", away_team: "MOCK Knicks", commence_time: tip(3), fetched_at: iso(m as number), snapshot_kind: kind, bookmaker: b, market: "moneyline", side, point: null, price_decimal: p.toFixed(3) });
      }
    }
  });
  return rows;
}

// scripted events, one new every poll, so ?mock=1 shows every cat state (marked MOCK on screen)
const SCRIPT: [string, string, string, string][] = [
  ["odds_clerk", "stats", "working", "morning snapshot: 8 events (mock)"], ["fact_clerk", "stats", "working", "fact sheets built (mock)"],
  ["analyst", "research", "debating", "analyst: valid (mock)"], ["skeptic", "research", "debating", "skeptic: valid (mock)"],
  ["head_of_desk", "management", "working", "meeting closed (mock)"], ["control_coin", "bettors", "sizing", "bet #1 (mock)"],
  ["bankroll_manager", "finance", "sizing", "sized bet #1 (mock)"], ["bet_recorder", "records", "working", "recorded bet #1 (mock)"],
  ["stats_collector", "stats", "waiting_data", "waiting for results (mock)"], ["api_budget_officer", "management", "budget_exhausted", "snapshot refused (mock)"],
  ["grader", "records", "working", "graded 1 bet (mock)"], ["bettor_shopper", "bettors", "waiting_data", "waiting for prices (mock)"],
];
const feed: Row[] = [];
let n = 0;
function nextEvents(): Row[] {
  const [agent, department, state, message] = SCRIPT[n % SCRIPT.length]!;
  n++;
  feed.push({ event_id: n, ts: new Date().toISOString(), agent, department, action: "mock", state, severity: "info", message });
  return feed.slice(-100);
}

export const mockSource: Source = { load: async () => dash, movement: async () => movement(), events: async () => nextEvents() };
