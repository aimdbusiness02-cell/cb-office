// Sprite sheet contract for the animated cats. Mirrors web/public/sprites/cats/manifest.json (written by scripts/make_cat_sheets.py).
export const CELL = 192;
export const COLS = 8;
export const SCALE = 0.4;                       // a 140 px cat in the sheet is about 56 px on the 1000 x 620 canvas
export const FEET_Y = 180;                      // anchor row for full-body animations
export const CUT_Y = 152;                       // anchor row for waist-up animations (the furniture top)

export type AnimName = "idle_stand" | "walk" | "sit_idle" | "sit_type" | "sit_wait" | "sit_sleep" | "meeting_listen" | "meeting_talk" | "count_coins" | "stamp_paper";

export const CAT_ANIMS: { name: AnimName; frames: number; fps: number; cut: boolean }[] = [
  { name: "idle_stand", frames: 4, fps: 4, cut: false }, { name: "walk", frames: 8, fps: 10, cut: false },
  { name: "sit_idle", frames: 4, fps: 4, cut: true }, { name: "sit_type", frames: 6, fps: 8, cut: true },
  { name: "sit_wait", frames: 6, fps: 5, cut: true }, { name: "sit_sleep", frames: 4, fps: 2, cut: true },
  { name: "meeting_listen", frames: 4, fps: 4, cut: true }, { name: "meeting_talk", frames: 6, fps: 8, cut: true },
  { name: "count_coins", frames: 6, fps: 6, cut: true }, { name: "stamp_paper", frames: 6, fps: 7, cut: true },
];

/** Which animation a cat plays once it has arrived at its place. `beat` alternates the speaker in a meeting. */
export function animFor(state: string, where: string, dept: string, slot: number, beat: number): AnimName {
  if (where === "meeting") return (beat + slot) % 3 === 0 ? "meeting_talk" : "meeting_listen";
  if (where === "finance") return "count_coins";
  switch (state) {
    case "waiting_data": return "sit_wait";
    case "budget_exhausted": return "sit_sleep";
    case "idle": return "sit_idle";
    default: return dept === "records" ? "stamp_paper" : "sit_type";
  }
}
