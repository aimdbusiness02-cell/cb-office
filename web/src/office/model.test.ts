import { describe, expect, it } from "vitest";
import { bubbleFor, OfficeModel, whereFor, type OfficeEvent } from "./model";
import { ROSTER } from "./roster";

const ev = (id: number, agent: string, dept: string, state: string): OfficeEvent =>
  ({ id, ts: 1000 + id, agent, dept, action: "a", state, severity: "info", message: `m${id}` });

describe("bubbles and places", () => {
  it("maps real states to the speech-bubble icons", () => {
    expect(bubbleFor("waiting_data")).toBe("question");
    expect(bubbleFor("debating")).toBe("chat");
    expect(bubbleFor("sizing")).toBe("coin");
    expect(bubbleFor("idle")).toBe("music");
    expect(bubbleFor("budget_exhausted")).toBe("zzz");
    expect(bubbleFor("working")).toBe("none");
  });
  it("sends debaters to the meeting room and sizers to the finance counter", () => {
    expect(whereFor("debating")).toBe("meeting");
    expect(whereFor("sizing")).toBe("finance");
    expect(whereFor("working")).toBe("desk");
  });
});

describe("office model", () => {
  it("starts with every cat idle at its desk", () => {
    const m = new OfficeModel(ROSTER);
    const v = m.views(0);
    expect(v.length).toBe(ROSTER.length);
    expect(v.every((c) => c.where === "desk" && c.bubble === "music" && !c.active)).toBe(true);
  });
  it("a real event makes the cat act, then it goes idle again", () => {
    const m = new OfficeModel(ROSTER);
    m.apply(ev(1, "analyst", "research", "debating"), 0, 1000);
    const a = m.views(500).find((c) => c.agent === "analyst")!;
    expect([a.where, a.bubble, a.active]).toEqual(["meeting", "chat", true]);
    const b = m.views(1500).find((c) => c.agent === "analyst")!;
    expect([b.where, b.bubble, b.active]).toEqual(["desk", "music", false]);
    expect(b.task).toBe("idle. Last: m1");
  });
  it("gives each cat in a room its own meeting seat", () => {
    const m = new OfficeModel(ROSTER);
    m.apply(ev(1, "analyst", "research", "debating"), 0, 1000);
    m.apply(ev(2, "skeptic", "research", "debating"), 0, 1000);
    const seats = m.views(10).filter((c) => c.where === "meeting").map((c) => c.slot).sort();
    expect(seats).toEqual([0, 1]);
  });
  it("budget exhausted keeps the zzz for a long time", () => {
    const m = new OfficeModel(ROSTER);
    m.apply(ev(1, "api_budget_officer", "management", "budget_exhausted"), 0, 1000);
    expect(m.views(10 * 60_000).find((c) => c.agent === "api_budget_officer")!.bubble).toBe("zzz");
    expect(m.views(30 * 60_000).find((c) => c.agent === "api_budget_officer")!.bubble).toBe("music");
  });
  it("adds a new cat when an unknown agent appears, in the department the event names", () => {
    const m = new OfficeModel(ROSTER);
    m.apply(ev(1, "bettor_new", "bettors", "sizing"), 0, 1000);
    const c = m.views(10).find((x) => x.agent === "bettor_new")!;
    expect([c.dept, c.where, c.bubble]).toEqual(["bettors", "finance", "coin"]);
  });
  it("keeps recent history per agent, newest first", () => {
    const m = new OfficeModel(ROSTER);
    for (let i = 1; i <= 10; i++) m.remember(ev(i, "grader", "records", "working"));
    const h = m.history("grader");
    expect(h.length).toBe(8);
    expect(h[0]!.id).toBe(10);
  });
});
