import { h, num, odds, when, type Child } from "./h";
import type { Row } from "./data";

const NS = "http://www.w3.org/2000/svg";
const COLORS = ["#e2787f", "#4f9fd8", "#2f9e72", "#d9a21b", "#8a6bc9", "#e07fb0", "#3aa6a6", "#a0805a", "#6d7a8a", "#c0623b", "#7ab648", "#b84fa0"];

function s(tag: string, attrs: Record<string, string | number>, ...kids: (SVGElement | string)[]): SVGElement {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  for (const c of kids) el.append(typeof c === "string" ? document.createTextNode(c) : c);
  return el;
}

// One line per bookmaker: price over our snapshots for one market and side. Hover a point to see book, time, line, price.
export function movementChart(rows: Row[], market: string, side: string): HTMLElement {
  const sel = rows.filter((r) => r.market === market && r.side === side);
  if (sel.length === 0) return h("p", {}, "No snapshots with this market yet.");
  const books = [...new Set(sel.map((r) => String(r.bookmaker)))].sort();
  const t = sel.map((r) => new Date(String(r.fetched_at)).getTime());
  const p = sel.map((r) => num(r.price_decimal) ?? 0);
  const t0 = Math.min(...t), t1 = Math.max(...t);
  let p0 = Math.min(...p), p1 = Math.max(...p);
  const pad = Math.max((p1 - p0) * 0.1, 0.02);
  p0 -= pad; p1 += pad;
  const W = 760, H = 300, L = 46, R = 12, T = 10, B = 28;
  const x = (ms: number): number => (t1 === t0 ? (L + W - R) / 2 : L + ((ms - t0) / (t1 - t0)) * (W - L - R));
  const y = (v: number): number => T + (1 - (v - p0) / (p1 - p0)) * (H - T - B);
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": `Odds movement by bookmaker, ${market} ${side}` });
  for (let i = 0; i <= 4; i++) {
    const v = p0 + ((p1 - p0) * i) / 4;
    svg.append(s("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "#e9dfef" }));
    svg.append(s("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", "font-size": 11, fill: "#8a8199" }, v.toFixed(2)));
  }
  svg.append(s("text", { x: L, y: H - 8, "font-size": 11, fill: "#8a8199" }, when(new Date(t0).toISOString())));
  svg.append(s("text", { x: W - R, y: H - 8, "text-anchor": "end", "font-size": 11, fill: "#8a8199" }, when(new Date(t1).toISOString())));
  books.forEach((book, i) => {
    const color = COLORS[i % COLORS.length]!;
    const mine = sel.filter((r) => r.bookmaker === book);
    const pts = mine.map((r) => `${x(new Date(String(r.fetched_at)).getTime())},${y(num(r.price_decimal) ?? 0)}`).join(" ");
    svg.append(s("polyline", { points: pts, fill: "none", stroke: color, "stroke-width": 2 }));
    for (const r of mine) {
      const line = num(r.point);
      const tip = `${book}  ${when(r.fetched_at)} (${String(r.snapshot_kind)})  ${line === null ? "" : "line " + line + "  "}price ${odds(r.price_decimal)}`;
      svg.append(s("circle", { cx: x(new Date(String(r.fetched_at)).getTime()), cy: y(num(r.price_decimal) ?? 0), r: 3.5, fill: color }, s("title", {}, tip)));
    }
  });
  const legend = h("div", { class: "legend" }, ...books.map((b, i): Child => h("span", {}, h("i", { style: `background:${COLORS[i % COLORS.length]}` }), b)));
  const box = h("div", {});
  box.append(svg as unknown as Node, legend);
  return box;
}
