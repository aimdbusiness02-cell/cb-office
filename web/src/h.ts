// Tiny DOM helper. Text always goes in as textContent, so nothing from the database can inject markup.
export type Child = Node | string | number | null | undefined | false;

export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Record<string, string> = {},
  ...kids: Child[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  for (const c of kids) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export const clear = (el: Element): void => el.replaceChildren();
export const num = (x: unknown): number | null => (x === null || x === undefined || x === "" ? null : Number(x));
export const money = (x: unknown): string => { const n = num(x); return n === null ? "n/a" : n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
export const pct = (x: unknown, d = 2): string => { const n = num(x); return n === null ? "n/a" : `${n >= 0 ? "+" : ""}${(n * 100).toFixed(d)}%`; };
export const odds = (x: unknown): string => { const n = num(x); return n === null ? "n/a" : n.toFixed(2); };
export const signClass = (x: unknown): string => { const n = num(x); return n === null || n === 0 ? "" : n > 0 ? "pos" : "neg"; };
export const when = (iso: unknown): string => (iso ? new Date(String(iso)).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "n/a");
export const ago = (iso: unknown): string => {
  if (!iso) return "never";
  const m = Math.round((Date.now() - new Date(String(iso)).getTime()) / 60000);
  return m < 1 ? "just now" : m < 90 ? `${m} min ago` : `${Math.round(m / 60)} h ago`;
};
