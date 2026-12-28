import limits from "./limits.generated.json";
import { movementChart } from "./chart";
import type { Dash, Row, Source } from "./data";
import { officeSection, type OfficeSection } from "./office";
import { ago, clear, h, money, num, odds, pct, signClass, when, type Child } from "./h";

export interface Opts { mock: boolean; onSignOut?: () => void; onSetup2fa?: (() => void) | undefined }

const str = (x: unknown): string => (x === null || x === undefined ? "" : String(x));
const sec = (title: string, cls: string, ...kids: Child[]): HTMLElement => h("section", { class: cls }, h("h2", {}, title), ...kids);
const stat = (label: string, value: string, cls = ""): HTMLElement => h("div", { class: "stat" }, h("small", {}, label), h("b", { class: cls }, value));

function table(heads: [string, boolean][], rows: Child[][]): HTMLElement {
  return h("table", {},
    h("thead", {}, h("tr", {}, ...heads.map(([t, n]) => h("th", n ? { class: "n" } : {}, t)))),
    h("tbody", {}, ...rows.map((r) => h("tr", {}, ...r.map((c, i) => h("td", heads[i]?.[1] ? { class: "n" } : {}, c))))));
}

function betLine(r: Row): string {
  const side = str(r.side), line = num(r.line);
  return `${str(r.market)} ${side}${line === null ? "" : " " + (line > 0 && str(r.market) === "spread" ? "+" : "") + line}`;
}

function meter(label: string, used: number, cap: number | null | undefined): HTMLElement {
  if (!cap) return h("div", { class: "meter" }, `${label}: ${used} used`);
  const f = Math.min(used / cap, 1);
  return h("div", { class: "meter" }, `${label}: ${used} / ${cap}`, h("div", { class: "bar" }, h("i", { class: f >= 0.8 ? "hot" : "", style: `width:${(f * 100).toFixed(0)}%` })));
}

function render(d: Dash, src: Source, o: Opts, root: HTMLElement, keep: { game: string; market: string }, office: OfficeSection): void {
  const real = d.overview.find((r) => r.scope === "real");
  const ctrl = d.overview.find((r) => r.scope === "control");
  const st = d.status;
  clear(root);
  if (o.mock) root.append(h("div", { class: "mock" }, "MOCK DATA: layout preview only, not real numbers"));
  const head = h("header", {}, h("h1", {}, "CB Office"),
    h("span", { class: "pill" }, `last tick ${ago(st?.last_tick_at)}`),
    h("span", { class: "pill" }, `odds credits left ${str(st?.credits_remaining) || "n/a"}`),
    h("span", { class: "pill" }, `last odds snapshot ${ago(st?.last_snapshot_at)} (${str(st?.last_snapshot_kind) || "n/a"})`));
  if (o.onSetup2fa) { const b = h("button", { class: "ghost" }, "Set up 2-step"); b.addEventListener("click", () => o.onSetup2fa?.()); head.append(b); }
  if (o.onSignOut) { const b = h("button", { class: "ghost" }, "Sign out"); b.addEventListener("click", () => o.onSignOut?.()); head.append(b); }
  root.append(head);

  const main = h("main", {});
  office.setDash(d);
  main.append(office.el);
  const gate = limits.gate_min_graded;
  const graded = num(real?.graded) ?? 0;
  main.append(sec("Overview", "wide", h("div", { class: "cards" },
    stat("Paper bankroll", money(d.bankroll?.bankroll)),
    stat("Bettors: graded bets", `${graded} / ${gate}`),
    stat("Bettors: avg CLV", pct(real?.clv_mean), signClass(real?.clv_mean)),
    stat("Bettors: profit", money(real?.profit), signClass(real?.profit)),
    stat("Control: avg CLV", `${pct(ctrl?.clv_mean)} (n=${str(ctrl?.clv_n ?? 0)})`, signClass(ctrl?.clv_mean)),
    stat("Open bets", str((num(real?.open_bets) ?? 0) + (num(ctrl?.open_bets) ?? 0)))),
  h("p", {}, "Judge by CLV and calibration, not profit. The control bettor is a pipeline check and should lose about the bookmaker's margin.")));

  const prov = limits.providers as Record<string, { daily: number | null; monthly: number | null }>;
  main.append(sec("API budget (UTC day and month)", "", ...d.budget.flatMap((r): Child[] => {
    const c = prov[str(r.provider)];
    return [h("b", {}, str(r.provider)), meter("today", num(r.used_today) ?? 0, c?.daily), meter("month", num(r.used_month) ?? 0, c?.monthly)];
  })));

  main.append(sec("Next games", "", table([["Game", false], ["Tip", false], ["Move", false]],
    d.upcoming.map((r) => [`${str(r.away_team)} @ ${str(r.home_team)}`, when(r.commence_time), str(r.movement_flag) || "n/a"]))));

  main.append(sec("Leaderboard", "wide", table([["Agent", false], ["Placed", true], ["Graded", true], ["Staked", true], ["Profit", true], ["CLV", true], ["CLV n", true]],
    d.agents.map((r) => [str(r.agent) + (r.is_control ? " (control)" : ""), str(r.placed), str(r.graded), money(r.staked), money(r.profit), pct(r.clv_mean), str(r.clv_n)]))));

  main.append(sec("Open bets", "wide", table([["Agent", false], ["Game", false], ["Bet", false], ["Odds", true], ["Stake", true], ["Tip", false]],
    d.open.map((r) => [str(r.agent), `${str(r.away_team)} @ ${str(r.home_team)}`, betLine(r), odds(r.decimal_odds), money(r.stake), when(r.tip_time)]))));

  main.append(sec("Latest bet slips", "", ...(d.slip.length ? d.slip.slice(0, 6).map((r) => h("div", { class: "slip" },
    h("b", {}, `${str(r.agent)}: ${betLine(r)} @ ${odds(r.decimal_odds)}`), h("div", {}, `${str(r.away_team)} @ ${str(r.home_team)}, stake ${money(r.stake)}`),
    h("p", {}, str(r.reasoning)))) : [h("p", {}, "No bets yet.")])));

  main.append(sec("Activity feed", "", h("ul", { class: "feed" }, ...d.events.map((r) => h("li", {}, `${when(r.ts)}  `, h("b", {}, str(r.agent)), ` ${str(r.action)} (${str(r.state)}) ${str(r.message)}`)))));

  main.append(sec("Recent bets", "wide", table([["Placed", false], ["Agent", false], ["Game", false], ["Bet", false], ["Odds", true], ["Stake", true], ["Result", false], ["Profit", true], ["CLV", true]],
    d.recent.slice(0, 30).map((r) => [when(r.placed_at), str(r.agent), `${str(r.away_team)} @ ${str(r.home_team)}`, betLine(r), odds(r.decimal_odds), money(r.stake),
      str(r.outcome) || str(r.status), money(r.profit), pct(r.clv)]))));

  // odds movement per bookmaker (The Odds API snapshots only)
  const chartBox = h("div", {});
  const gameSel = h("select", {}, ...d.games.map((g) => h("option", { value: str(g.event_id) }, `${str(g.away_team)} @ ${str(g.home_team)}  ${when(g.commence_time)}`)));
  const mk = h("select", {},
    ...[["moneyline|home", "Moneyline, home"], ["moneyline|away", "Moneyline, away"], ["spread|home", "Spread, home"], ["spread|away", "Spread, away"], ["total|over", "Total, over"], ["total|under", "Total, under"]]
      .map(([v, t]) => h("option", { value: v! }, t!)));
  if (keep.game) gameSel.value = keep.game;
  if (keep.market) mk.value = keep.market;
  const draw = async (): Promise<void> => {
    keep.game = gameSel.value; keep.market = mk.value;
    clear(chartBox);
    if (!gameSel.value) { chartBox.append(h("p", {}, "No games yet.")); return; }
    try {
      const rows = await src.movement(gameSel.value);
      const [m, s] = mk.value.split("|");
      chartBox.append(movementChart(rows, m!, s!), h("small", {}, "Decimal prices from our own saved snapshots. Spread and total lines can differ by book: hover a point for its line."));
    } catch (e) { chartBox.append(h("p", { class: "err" }, e instanceof Error ? e.message : "Could not load movement.")); }
  };
  gameSel.addEventListener("change", () => void draw());
  mk.addEventListener("change", () => void draw());
  main.append(sec("Odds movement by sportsbook", "wide", h("div", {}, gameSel, " ", mk), chartBox));
  void draw();
  root.append(main);
}

export function startDashboard(root: HTMLElement, src: Source, o: Opts): void {
  const keep = { game: "", market: "moneyline|home" };
  const office = officeSection(src, o.mock);
  const load = async (): Promise<void> => {
    try { render(await src.load(), src, o, root, keep, office); }
    catch (e) { clear(root); root.append(h("p", { class: "err", style: "padding:16px" }, e instanceof Error ? e.message : "Load failed.")); }
  };
  void load();
  if (!o.mock) window.setInterval(() => void load(), 120000);
}
