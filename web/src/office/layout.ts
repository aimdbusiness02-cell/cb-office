import type { Pos } from "./iso";

export type Dept = "stats" | "research" | "bettors" | "management" | "finance" | "records";

export interface Room { id: string; label: string; dept?: Dept; x: number; y: number; w: number; h: number; tint: number; tint2: number }

// 3 x 3 blocks of 6 x 4 cells. Departments sit in the first six; meeting table in the middle.
export const ROOMS: Room[] = [
  { id: "stats", label: "Stats", dept: "stats", x: 0, y: 0, w: 6, h: 4, tint: 0xdcecfb, tint2: 0xcfe3f7 },
  { id: "research", label: "Research", dept: "research", x: 6, y: 0, w: 6, h: 4, tint: 0xe9e0fa, tint2: 0xddd1f5 },
  { id: "management", label: "Management", dept: "management", x: 12, y: 0, w: 6, h: 4, tint: 0xfbefd2, tint2: 0xf7e5bd },
  { id: "bettors", label: "Bettors", dept: "bettors", x: 0, y: 4, w: 6, h: 4, tint: 0xfbe1e8, tint2: 0xf7d3de },
  { id: "meeting", label: "Meeting room", x: 6, y: 4, w: 6, h: 4, tint: 0xf3eadf, tint2: 0xeadfce },
  { id: "finance", label: "Finance", dept: "finance", x: 12, y: 4, w: 6, h: 4, tint: 0xd9f1e6, tint2: 0xcbe9dc },
  { id: "break", label: "Break room", x: 0, y: 8, w: 6, h: 4, tint: 0xfdf3e3, tint2: 0xf9e9d0 },
  { id: "records", label: "Records", dept: "records", x: 6, y: 8, w: 6, h: 4, tint: 0xfbe6d6, tint2: 0xf6d9c3 },
  { id: "lobby", label: "Lobby", x: 12, y: 8, w: 6, h: 4, tint: 0xeaf4e1, tint2: 0xdeecd2 },
];

// uniform colour per department
export const DEPT_COLOR: Record<Dept, number> = {
  stats: 0x7fc4f2, research: 0xb79cee, bettors: 0xf59ab2, management: 0xf3cb78, finance: 0x7fd1b0, records: 0xeeab80,
};

export const OUTLINE = 0x3b3350;

export function roomOf(id: string): Room {
  const r = ROOMS.find((x) => x.id === id);
  if (!r) throw new Error(`no room ${id}`);
  return r;
}

export function isDept(x: string): x is Dept {
  return x in DEPT_COLOR;
}

// Desk k of a department room: three desks per row, two rows (more cats wrap with a small shift).
export function deskAt(r: Room, k: number): { desk: Pos; seat: Pos } {
  const slot = k % 6, wrap = Math.floor(k / 6) * 0.3;
  const col = slot % 3, row = Math.floor(slot / 3);
  const desk = { gx: r.x + 0.8 + col * 1.9 + wrap, gy: r.y + 0.6 + row * 1.9 };
  return { desk, seat: { gx: desk.gx + 0.75, gy: desk.gy + 1.15 } };
}

export const MEETING_TABLE = { gx: 7.0, gy: 5.2, w: 4.2, d: 1.6, h: 12 };

export function meetingSeat(i: number): Pos {          // seat floor point (kept for the shape-drawn fallback cats)
  const row = i % 6 < 3 ? 0 : 1, col = i % 3;
  return { gx: 7.7 + col * 1.4 + row * 0.7, gy: 4.6 - row * 0.45 };
}

export const FINANCE_COUNTER = { gx: 13.2, gy: 4.5, w: 3.8, d: 0.8, h: 22 };

export function financeSpot(i: number): Pos {
  return { gx: 13.9 + (i % 3) * 1.3 + Math.floor(i / 3) * 0.4, gy: 4.2 };
}

/** Where a sprite cat is drawn once it has arrived: seated or standing BEHIND furniture, cut off at the furniture top. */
export interface Perch { at: { gx: number; gy: number; gz: number }; depthAt: { gx: number; gy: number }; depthExtra: number }

export function deskPerch(r: Room, k: number): { floor: Pos; perch: Perch } {
  const { desk } = deskAt(r, k);
  return { floor: { gx: desk.gx + 0.75, gy: desk.gy - 0.3 }, perch: { at: { gx: desk.gx + 0.75, gy: desk.gy + 0.5, gz: 12 }, depthAt: { gx: desk.gx + 0.75, gy: desk.gy + 0.8 }, depthExtra: -2 } };
}

export function meetingPerch(i: number): { floor: Pos; perch: Perch } {
  const row = i % 6 < 3 ? 0 : 1, col = i % 3;
  const gx = 7.7 + col * 1.4 + row * 0.7;
  const t = MEETING_TABLE;
  return { floor: { gx, gy: 4.6 - row * 0.45 }, perch: { at: { gx, gy: 5.6 - row * 0.3, gz: t.h }, depthAt: { gx: t.gx + t.w / 2, gy: t.gy + t.d }, depthExtra: -2 - row * 3 } };
}

export function financePerch(i: number): { floor: Pos; perch: Perch } {
  const floor = financeSpot(i), f = FINANCE_COUNTER;
  return { floor, perch: { at: { gx: floor.gx, gy: f.gy + 0.4, gz: f.h }, depthAt: { gx: f.gx + f.w / 2, gy: f.gy + f.d }, depthExtra: -2 } };
}
