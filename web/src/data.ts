import { getClient } from "./supa";

export type Row = Record<string, unknown>;

export interface Dash {
  bankroll: Row | null;
  overview: Row[];
  agents: Row[];
  open: Row[];
  recent: Row[];
  slip: Row[];
  budget: Row[];
  status: Row | null;
  events: Row[];
  upcoming: Row[];
  games: Row[];
}

export interface Source {
  load(): Promise<Dash>;
  movement(eventId: string): Promise<Row[]>;
  events(): Promise<Row[]>;
}

async function view(name: string): Promise<Row[]> {
  const { data, error } = await getClient().from(name).select("*");
  if (error) throw new Error(`${name}: ${error.message}`);
  return (data ?? []) as Row[];
}

export const liveSource: Source = {
  events: () => view("v_events"),
  async load() {
    const [bankroll, overview, agents, open, recent, slip, budget, status, events, upcoming, games] = await Promise.all([
      view("v_bankroll"), view("v_overview"), view("v_agents"), view("v_open_bets"), view("v_recent_bets"),
      view("v_bet_slip"), view("v_budget"), view("v_status"), view("v_events"), view("v_upcoming"), view("v_games"),
    ]);
    return { bankroll: bankroll[0] ?? null, overview, agents, open, recent, slip, budget, status: status[0] ?? null, events, upcoming, games };
  },
  async movement(eventId: string) {
    const { data, error } = await getClient().from("v_odds_movement").select("*").eq("event_id", eventId)
      .order("fetched_at", { ascending: true }).limit(1000);
    if (error) throw new Error(`v_odds_movement: ${error.message}`);
    return (data ?? []) as Row[];
  },
};
