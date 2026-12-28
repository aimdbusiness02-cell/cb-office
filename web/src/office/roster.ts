import type { Dept } from "./layout";

// Agents that exist in the code today, in desk order. More cats appear by themselves when new agents show up in the data.
export const ROSTER: [string, Dept][] = [
  ["stats_collector", "stats"], ["odds_clerk", "stats"], ["schedule_clerk", "stats"], ["fact_clerk", "stats"],
  ["analyst", "research"], ["skeptic", "research"],
  ["control_coin", "bettors"], ["bettor_shopper", "bettors"], ["bettor_shopper_spread", "bettors"],
  ["bettor_shopper_total", "bettors"], ["bettor_sharp", "bettors"], ["bettor_sharp_spread", "bettors"],
  ["bettor_sharp_total", "bettors"], ["bettor_sides", "bettors"],
  ["head_of_desk", "management"], ["risk_officer", "management"], ["api_budget_officer", "management"],
  ["bankroll_manager", "finance"],
  ["bet_recorder", "records"], ["grader", "records"], ["auditor", "records"],
];

const FUR = [0xf2a65a, 0x9aa5b1, 0xf5e6c8, 0x4a4458, 0xffffff, 0xb07d56, 0xe8c07a];

export function furFor(agent: string): number {
  let h = 0;
  for (const c of agent) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return FUR[h % FUR.length]!;
}

export const prettyName = (agent: string): string => agent.replace(/_/g, " ");
