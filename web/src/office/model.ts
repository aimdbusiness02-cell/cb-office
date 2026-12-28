// The office model: pure logic, no drawing. It turns REAL events (agent, action, state, time) into what each cat does.
// Nothing here invents work: a cat is busy only for a short time after a real event, otherwise it is idle at its desk.
import { isDept, type Dept } from "./layout";

export type Bubble = "none" | "question" | "chat" | "coin" | "music" | "zzz";
export type Where = "desk" | "meeting" | "finance";

export interface OfficeEvent { id: number; ts: number; agent: string; dept: string; action: string; state: string; severity: string; message: string }

export interface CatView {
  agent: string; dept: Dept; idx: number; where: Where; slot: number; state: string; bubble: Bubble; active: boolean;
  task: string; lastAt: number | null;
}

export const TTL = { live: 25_000, replay: 3_200, zzz: 20 * 60_000 };

export function bubbleFor(state: string): Bubble {
  switch (state) {
    case "waiting_data": return "question";
    case "debating": return "chat";
    case "sizing": return "coin";
    case "budget_exhausted": return "zzz";
    case "idle": return "music";
    default: return "none";      // working: typing at the desk
  }
}

export function whereFor(state: string): Where {
  return state === "debating" ? "meeting" : state === "sizing" ? "finance" : "desk";
}

interface Cat { agent: string; dept: Dept; idx: number; act: { ev: OfficeEvent; until: number } | null; last: OfficeEvent | null }

export class OfficeModel {
  private cats = new Map<string, Cat>();
  private perDept = new Map<Dept, number>();
  private hist = new Map<string, OfficeEvent[]>();

  constructor(roster: [string, Dept][]) {
    for (const [a, d] of roster) this.register(a, d);
  }

  register(agent: string, dept: string): Cat {
    const have = this.cats.get(agent);
    if (have) return have;
    const d: Dept = isDept(dept) ? dept : "management";
    const idx = this.perDept.get(d) ?? 0;
    this.perDept.set(d, idx + 1);
    const c: Cat = { agent, dept: d, idx, act: null, last: null };
    this.cats.set(agent, c);
    return c;
  }

  /** Remember an event (history and "last") without making the cat act. */
  remember(ev: OfficeEvent): void {
    const c = this.register(ev.agent, ev.dept);
    const list = this.hist.get(ev.agent) ?? [];
    if (!list.some((e) => e.id === ev.id)) list.push(ev);
    list.sort((a, b) => b.id - a.id);
    this.hist.set(ev.agent, list.slice(0, 8));
    if (!c.last || ev.id >= c.last.id) c.last = ev;
  }

  /** A real event happened: the cat acts for ttl ms (zzz lasts longer). */
  apply(ev: OfficeEvent, now: number, ttl: number): void {
    this.remember(ev);
    const c = this.register(ev.agent, ev.dept);
    c.act = { ev, until: now + (ev.state === "budget_exhausted" ? Math.max(ttl, TTL.zzz) : ttl) };
  }

  stopAll(): void {
    for (const c of this.cats.values()) c.act = null;
  }

  history(agent: string): OfficeEvent[] {
    return this.hist.get(agent) ?? [];
  }

  views(now: number): CatView[] {
    const used: Record<Where, number> = { desk: 0, meeting: 0, finance: 0 };
    const out: CatView[] = [];
    const sorted = [...this.cats.values()].sort((a, b) => (a.agent < b.agent ? -1 : 1));
    for (const c of sorted) {
      const active = c.act !== null && now < c.act.until;
      const state = active ? c.act!.ev.state : "idle";
      const where = whereFor(state);
      const slot = where === "desk" ? c.idx : used[where]++;
      const task = active ? c.act!.ev.message || c.act!.ev.action
        : c.last ? `idle. Last: ${c.last.message || c.last.action}` : "idle, nothing yet";
      out.push({ agent: c.agent, dept: c.dept, idx: c.idx, where, slot, state, bubble: bubbleFor(state), active, task, lastAt: c.last ? c.last.ts : null });
    }
    return out;
  }
}

export function toOfficeEvent(r: Record<string, unknown>): OfficeEvent {
  return {
    id: Number(r.event_id), ts: Date.parse(String(r.ts)), agent: String(r.agent ?? ""), dept: String(r.department ?? ""),
    action: String(r.action ?? ""), state: String(r.state ?? "working"), severity: String(r.severity ?? "info"), message: String(r.message ?? ""),
  };
}
