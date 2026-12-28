// The office section of the dashboard: Phaser canvas + side panel. Fed only by the real event stream (v_events).
import type { Dash, Row, Source } from "../data";
import { ago, h, money, odds } from "../h";
import { CANVAS_H, CANVAS_W } from "./iso";
import { DEPT_COLOR } from "./layout";
import { OfficeModel, TTL, toOfficeEvent, type OfficeEvent } from "./model";
import { prettyName, ROSTER } from "./roster";

const POLL_MS = 15_000, MOCK_POLL_MS = 4_000, REPLAY_STEP_MS = 3_500, REPLAY_COUNT = 40;
const hex = (c: number): string => `#${c.toString(16).padStart(6, "0")}`;

export interface OfficeSection { el: HTMLElement; setDash(d: Dash): void }

export function officeSection(src: Source, mock: boolean): OfficeSection {
  const model = new OfficeModel(ROSTER);
  let selected: string | null = null;
  let dash: Dash | null = null;
  let seenMax = 0;
  let replaying = false;
  let allEvents: OfficeEvent[] = [];
  let replayTimer: number | undefined;

  const badge = h("span", { class: "badge" }, "...");
  const replayBtn = h("button", { class: "ghost" }, "Replay last events");
  const host = h("div", { class: "stage" });
  const panel = h("div", { class: "panel" }, h("p", {}, "Click a cat to see its task."));
  const el = h("section", { class: "wide office" }, h("h2", {}, "Office ", badge, " ", replayBtn),
    h("div", { class: "office-row" }, host, panel));

  const isLive = (): boolean => {
    const t = dash?.status?.last_tick_at;
    return !!t && Date.now() - Date.parse(String(t)) < 20 * 60_000;
  };
  const refreshBadge = (): void => {
    if (replaying) { badge.textContent = "REPLAY"; badge.className = "badge replay"; return; }
    if (isLive()) { badge.textContent = "LIVE"; badge.className = "badge live"; return; }
    badge.textContent = "IDLE: between job windows"; badge.className = "badge replay";
  };

  function ingest(rows: Row[], first: boolean): void {
    const evs = rows.map(toOfficeEvent).filter((e) => Number.isFinite(e.id)).sort((a, b) => a.id - b.id);
    allEvents = evs;
    for (const e of evs) {
      if (e.id <= seenMax && !first) continue;
      if (first || replaying) model.remember(e);
      else {
        const age = Date.now() - e.ts;
        model.apply(e, Date.now(), Math.max(0, TTL.live - Math.max(0, age)));
      }
    }
    if (first) {           // events from the last minute still show as live activity
      for (const e of evs) { const age = Date.now() - e.ts; if (age < 60_000) model.apply(e, Date.now(), TTL.live - age); }
    }
    seenMax = Math.max(seenMax, ...evs.map((e) => e.id), 0);
  }

  async function poll(first = false): Promise<void> {
    try { ingest(await src.events(), first); } catch { /* the dashboard shows load errors; the office just waits */ }
    refreshBadge();
  }

  replayBtn.addEventListener("click", () => {
    if (replaying) return;
    const list = allEvents.slice(-REPLAY_COUNT);
    if (list.length === 0) return;
    replaying = true; model.stopAll(); refreshBadge(); replayBtn.disabled = true;
    let i = 0;
    const step = (): void => {
      const e = list[i++];
      if (!e) { replaying = false; replayBtn.disabled = false; refreshBadge(); return; }
      model.apply(e, Date.now(), TTL.replay);
      replayTimer = window.setTimeout(step, REPLAY_STEP_MS);
    };
    if (replayTimer) window.clearTimeout(replayTimer);
    step();
  });

  function renderPanel(): void {
    if (!selected) return;
    const v = model.views(Date.now()).find((c) => c.agent === selected);
    if (!v) return;
    const evs = model.history(v.agent).slice(0, 5);
    const bets = (dash?.recent ?? []).filter((r) => r.agent === v.agent).slice(0, 5);
    const parts: (Node | null)[] = [
      h("h3", { style: `border-left:8px solid ${hex(DEPT_COLOR[v.dept])};padding-left:8px` }, prettyName(v.agent)),
      h("small", {}, `${v.dept} department`),
      h("p", {}, h("b", {}, v.active ? "Doing now: " : "Status: "), v.task),
      h("h4", {}, "Recent events"),
      evs.length ? h("ul", { class: "feed" }, ...evs.map((e) => h("li", {}, `${ago(new Date(e.ts).toISOString())}: ${e.message || e.action}`))) : h("p", {}, "None yet."),
      v.dept === "bettors" ? h("h4", {}, "Recent bets") : null,
      v.dept === "bettors" ? (bets.length ? h("ul", { class: "feed" }, ...bets.map((b) => h("li", {},
        `${String(b.market)} ${String(b.side)} on ${String(b.away_team)} @ ${String(b.home_team)}: ${odds(b.decimal_odds)}, stake ${money(b.stake)}, ${String(b.outcome ?? b.status)}`))) : h("p", {}, "No bets yet.")) : null,
    ];
    panel.replaceChildren(...parts.filter((x): x is Node => x !== null));
  }

  async function boot(): Promise<void> {
    const mod = await import("phaser");
    const Phaser = mod.default;
    const { makeScene } = await import("./scene");
    const Scene = makeScene(Phaser, { model, onSelect: (a) => { selected = a; if (!a) panel.replaceChildren(h("p", {}, "Click a cat to see its task.")); else renderPanel(); }, selected: () => selected });
    new Phaser.Game({
      type: Phaser.CANVAS, parent: host, width: CANVAS_W, height: CANVAS_H, backgroundColor: "#fdf6ee", banner: false, audio: { noAudio: true },
      scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_HORIZONTALLY }, scene: Scene,
    });
  }

  void boot().catch((e: unknown) => host.replaceChildren(h("p", { class: "err" }, e instanceof Error ? e.message : "Office failed to start.")));
  void poll(true);
  window.setInterval(() => void poll(false), mock ? MOCK_POLL_MS : POLL_MS);
  window.setInterval(() => { renderPanel(); refreshBadge(); }, 1000);

  return { el, setDash(d: Dash) { dash = d; refreshBadge(); } };
}
