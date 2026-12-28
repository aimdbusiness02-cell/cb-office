// The Phaser scene: draws the cutaway isometric office with original shapes (no copied art) and moves the cats.
// All behaviour comes from OfficeModel, which is fed only by real events.
import type PhaserNS from "phaser";
import { CANVAS_H, CANVAS_W, GRID_H, GRID_W, toScreen, type Pos, type Pt } from "./iso";
import { DEPT_COLOR, FINANCE_COUNTER, MEETING_TABLE, OUTLINE, ROOMS, deskAt, deskPerch, financePerch, financeSpot, meetingPerch, meetingSeat, roomOf, type Perch } from "./layout";
import { CAT_ANIMS, COLS, CELL, CUT_Y, FEET_Y, SCALE, animFor } from "./sprites";
import type { Bubble, CatView, OfficeModel } from "./model";
import { ROSTER, furFor, prettyName } from "./roster";

type P = typeof PhaserNS;
export interface SceneDeps { model: OfficeModel; onSelect: (agent: string | null) => void; selected: () => string | null }

const BUBBLE_TEXT: Record<Exclude<Bubble, "none">, string> = { question: "?", chat: "...", coin: "$", music: "\u266A", zzz: "Zzz" };

function shade(c: number, f: number): number {
  const r = Math.min(255, Math.round(((c >> 16) & 255) * f)), g = Math.min(255, Math.round(((c >> 8) & 255) * f)), b = Math.min(255, Math.round((c & 255) * f));
  return (r << 16) | (g << 8) | b;
}

export function makeScene(Phaser: P, deps: SceneDeps) {
  interface Sprite {
    box: PhaserNS.GameObjects.Container; art: PhaserNS.GameObjects.Container; ring: PhaserNS.GameObjects.Graphics;
    bubble: PhaserNS.GameObjects.Container; bubbleText: PhaserNS.GameObjects.Text; bubbleBg: PhaserNS.GameObjects.Graphics;
    key: string; kind: Bubble; walking: boolean;
    spr: PhaserNS.GameObjects.Sprite | null; label: PhaserNS.GameObjects.Text; ringG: PhaserNS.GameObjects.Graphics;
    floor: Pt; perch: Perch | null; flip: boolean; mode: string; anim: string;
  }

  return class OfficeScene extends Phaser.Scene {
    private sprites = new Map<string, Sprite>();

    constructor() { super("office"); }

    preload(): void {
      const base = (import.meta as unknown as { env?: { BASE_URL?: string } }).env?.BASE_URL ?? "/";
      for (const [agent] of ROSTER) this.load.spritesheet(`cat_${agent}`, `${base}sprites/cats/cat_${agent}.png`, { frameWidth: CELL, frameHeight: CELL });
      this.load.on("loaderror", () => { /* a missing sheet just means that cat is drawn with shapes */ });
    }

    private hasArt(agent: string): boolean { return this.textures.exists(`cat_${agent}`); }

    private makeAnims(): void {
      for (const [agent] of ROSTER) {
        if (!this.hasArt(agent)) continue;
        CAT_ANIMS.forEach((a, row) => {
          const key = `${agent}_${a.name}`;
          if (this.anims.exists(key)) return;
          this.anims.create({ key, frames: this.anims.generateFrameNumbers(`cat_${agent}`, { start: row * COLS, end: row * COLS + a.frames - 1 }), frameRate: a.fps, repeat: -1 });
        });
      }
    }

    create(): void {
      this.cameras.main.setBackgroundColor("#fdf6ee");
      this.makeAnims();
      this.drawFloors();
      this.drawWalls();
      this.drawFurniture();
      this.input.on("pointerdown", (_p: unknown, over: unknown[]) => { if (over.length === 0) deps.onSelect(null); });
    }

    // ---------- drawing helpers ----------
    private poly(g: PhaserNS.GameObjects.Graphics, pts: Pt[], fill: number, line = OUTLINE, width = 2): void {
      g.fillStyle(fill, 1);
      g.fillPoints(pts, true);
      if (width > 0) { g.lineStyle(width, line, 1); g.strokePoints(pts, true); }
    }

    /** An isometric box: footprint w x d at (gx, gy), height h px. */
    private box(gx: number, gy: number, w: number, d: number, h: number, color: number, depthExtra = 0): PhaserNS.GameObjects.Graphics {
      const g = this.add.graphics();
      const A = (z: number) => toScreen(gx, gy, z), B = (z: number) => toScreen(gx + w, gy, z);
      const C = (z: number) => toScreen(gx + w, gy + d, z), D = (z: number) => toScreen(gx, gy + d, z);
      this.poly(g, [D(0), C(0), C(h), D(h)], shade(color, 0.86));          // front-left face
      this.poly(g, [C(0), B(0), B(h), C(h)], shade(color, 0.72));          // front-right face
      this.poly(g, [A(h), B(h), C(h), D(h)], color);                       // top
      g.setDepth(toScreen(gx + w / 2, gy + d).y + depthExtra);
      return g;
    }

    private drawFloors(): void {
      const g = this.add.graphics().setDepth(0);
      for (const r of ROOMS) {
        for (let x = r.x; x < r.x + r.w; x++) {
          for (let y = r.y; y < r.y + r.h; y++) {
            const a = toScreen(x, y), b = toScreen(x + 1, y), c = toScreen(x + 1, y + 1), d = toScreen(x, y + 1);
            this.poly(g, [a, b, c, d], (x + y) % 2 === 0 ? r.tint : r.tint2, 0xffffff, 1);
          }
        }
        const t = toScreen(r.x + r.w / 2, r.y + r.h - 0.2);
        this.add.text(t.x, t.y, r.label.toUpperCase(), { fontFamily: "system-ui, sans-serif", fontSize: "10px", color: "#6d6585", backgroundColor: "#fffaf3dd", padding: { x: 4, y: 1 } })
          .setOrigin(0.5).setDepth(9000);
      }
    }

    private drawWalls(): void {
      const g = this.add.graphics().setDepth(2);
      const H = 70, wall = 0xfffaf3;
      this.poly(g, [toScreen(0, 0), toScreen(GRID_W, 0), toScreen(GRID_W, 0, H), toScreen(0, 0, H)], shade(wall, 0.96));
      this.poly(g, [toScreen(0, 0), toScreen(0, GRID_H), toScreen(0, GRID_H, H), toScreen(0, 0, H)], shade(wall, 0.88));
      for (const wx of [2, 8, 14]) {       // windows on the back wall
        this.poly(g, [toScreen(wx, 0, 28), toScreen(wx + 2.4, 0, 28), toScreen(wx + 2.4, 0, 56), toScreen(wx, 0, 56)], 0xcfe8fb);
      }
      for (const wy of [2, 8]) {           // windows on the left wall
        this.poly(g, [toScreen(0, wy, 28), toScreen(0, wy + 2.4, 28), toScreen(0, wy + 2.4, 56), toScreen(0, wy, 56)], 0xcfe8fb);
      }
      // low dividers between rooms, with a 2-cell doorway in the middle of every border
      for (const gx of [6, 12]) for (const gy0 of [0, 4, 8]) {
        this.box(gx - 0.07, gy0, 0.14, 1.8, 14, 0xffffff);
        this.box(gx - 0.07, gy0 + 2.2, 0.14, 1.8, 14, 0xffffff);
      }
      for (const gy of [4, 8]) for (const gx0 of [0, 6, 12]) {
        this.box(gx0, gy - 0.07, 1.8, 0.14, 14, 0xffffff);
        this.box(gx0 + 2.2, gy - 0.07, 1.8, 0.14, 14, 0xffffff);
        this.box(gx0 + 4.2, gy - 0.07, 1.8, 0.14, 14, 0xffffff);
      }
    }

    private desks = new Set<string>();

    /** One desk with monitor and chair per cat that exists: no empty desks. */
    private ensureDesk(dept: string, idx: number): void {
      const key = `${dept}:${idx}`;
      if (this.desks.has(key)) return;
      this.desks.add(key);
      const r = ROOMS.find((x) => x.dept === dept);
      if (!r) return;
      const { desk } = deskAt(r, idx);
      this.box(desk.gx + 0.53, desk.gy - 0.55, 0.44, 0.44, 8, 0xd9cfe6, -40);                    // chair (behind the desk: the cat sits behind it)
      this.box(desk.gx, desk.gy, 1.5, 0.8, 12, 0xf4e3c8);                                         // desk
      this.box(desk.gx + 1.05, desk.gy + 0.2, 0.36, 0.1, 12, 0x6d6585, 2).setPosition(0, -12);   // monitor on the desk, to the side of the cat
    }

    private drawFurniture(): void {
      // meeting table and chairs
      const t = MEETING_TABLE;
      this.box(t.gx, t.gy, t.w, t.d, t.h, 0xe8d3b4);
      for (let i = 0; i < 6; i++) {
        const s = meetingSeat(i);
        this.box(s.gx - 0.2, s.gy - 0.05, 0.4, 0.4, 8, 0xd9cfe6, -40);
      }
      // finance counter
      const f = FINANCE_COUNTER;
      this.box(f.gx, f.gy, f.w, f.d, f.h, 0xbfe8d4);
      this.box(f.gx + 0.4, f.gy + 0.1, 0.5, 0.3, f.h + 8, 0xf3cb78, 4);                         // till
      // records room: shelves along the back, filing cabinets
      const rec = roomOf("records");
      for (let i = 0; i < 4; i++) this.box(rec.x + 0.6 + i * 1.3, rec.y + 0.5, 1.0, 0.6, 46, 0xe8c4a8);
      this.box(rec.x + 4.8, rec.y + 2.6, 0.7, 0.7, 28, 0xcfc3dd);
      // break room: vending machine, water cooler, sofa, plant
      const br = roomOf("break");
      this.box(br.x + 0.6, br.y + 0.6, 1.0, 0.9, 54, 0xf59ab2);
      this.box(br.x + 0.75, br.y + 1.3, 0.7, 0.1, 40, 0xfff4cf, 3);
      this.box(br.x + 2.2, br.y + 0.7, 0.55, 0.55, 30, 0xbfe0f8);
      this.box(br.x + 3.2, br.y + 2.4, 2.2, 0.9, 14, 0xb79cee);
      this.box(br.x + 3.2, br.y + 2.2, 2.2, 0.25, 30, 0x9b82d6);
      this.box(br.x + 5.2, br.y + 0.6, 0.5, 0.5, 20, 0x8fd6b8);
      // lobby: rug-like low block and plants
      const lo = roomOf("lobby");
      this.box(lo.x + 1.5, lo.y + 1.2, 3, 1.8, 2, 0xf6c7d4);
      this.box(lo.x + 0.5, lo.y + 0.5, 0.5, 0.5, 24, 0x8fd6b8);
      this.box(lo.x + 5.0, lo.y + 3.0, 0.5, 0.5, 24, 0x8fd6b8);
    }

    // ---------- cats ----------
    private spotFor(v: CatView): Pos {
      if (this.hasArt(v.agent)) return this.placeFor(v).floor;
      if (v.where === "meeting") return meetingSeat(v.slot);
      if (v.where === "finance") return financeSpot(v.slot);
      const room = ROOMS.find((r) => r.dept === v.dept)!;
      return deskAt(room, v.idx).seat;
    }

    /** Floor point to walk to, and (for sprite cats) where the waist-up cat is drawn once it has arrived. */
    private placeFor(v: CatView): { floor: Pos; perch: Perch | null } {
      if (v.where === "meeting") return meetingPerch(v.slot);
      if (v.where === "finance") return financePerch(v.slot);
      return deskPerch(ROOMS.find((r) => r.dept === v.dept)!, v.idx);
    }

    private makeCat(v: CatView): Sprite {
      this.ensureDesk(v.dept, v.idx);
      const uniform = DEPT_COLOR[v.dept], fur = furFor(v.agent);
      const p = toScreen(this.spotFor(v).gx, this.spotFor(v).gy);
      const box = this.add.container(p.x, p.y);
      const ring = this.add.graphics();
      ring.setVisible(false);
      const ringG = this.add.graphics().setDepth(9400).setVisible(false);
      ringG.lineStyle(3, 0xf3cb78, 1).strokeEllipse(0, 0, 40, 14);
      const art0 = this.hasArt(v.agent);
      const g = this.add.graphics();
      if (art0) { /* sprite cat: no shape drawing */ } else {
      g.fillStyle(OUTLINE, 0.15).fillEllipse(0, 2, 28, 8);
      g.lineStyle(7, OUTLINE, 1).strokePoints([{ x: 10, y: -10 }, { x: 21, y: -13 }, { x: 25, y: -24 }, { x: 20, y: -33 }], false);   // tail
      g.lineStyle(3.5, fur, 1).strokePoints([{ x: 10, y: -10 }, { x: 21, y: -13 }, { x: 25, y: -24 }, { x: 20, y: -33 }], false);
      g.fillStyle(fur, 1).fillEllipse(-6, -1, 11, 6).fillEllipse(6, -1, 11, 6);                                                    // feet
      g.lineStyle(2.5, OUTLINE, 1).strokeEllipse(-6, -1, 11, 6).strokeEllipse(6, -1, 11, 6);
      g.fillStyle(uniform, 1).fillEllipse(0, -14, 26, 24);                                                                           // uniform body
      g.lineStyle(3, OUTLINE, 1).strokeEllipse(0, -14, 26, 24);
      g.fillStyle(shade(uniform, 0.8), 1).fillRect(-2, -24, 4, 9);                                                                   // tie
      g.fillStyle(fur, 1).fillTriangle(-13, -40, -11, -54, -3, -46).fillTriangle(13, -40, 11, -54, 3, -46);                         // ears
      g.lineStyle(3, OUTLINE, 1).strokeTriangle(-13, -40, -11, -54, -3, -46).strokeTriangle(13, -40, 11, -54, 3, -46);
      g.fillStyle(0xf6b6c4, 1).fillTriangle(-10, -43, -10, -50, -6, -46).fillTriangle(10, -43, 10, -50, 6, -46);
      g.fillStyle(fur, 1).fillCircle(0, -34, 13);                                                                                    // head
      g.lineStyle(3, OUTLINE, 1).strokeCircle(0, -34, 13);
      g.fillStyle(OUTLINE, 1).fillCircle(-5, -35, 2).fillCircle(5, -35, 2);                                                         // eyes
      g.fillStyle(0xe2787f, 1).fillTriangle(-2, -31, 2, -31, 0, -28);                                                                // nose
      g.lineStyle(1.5, OUTLINE, 1).lineBetween(-7, -30, -17, -32).lineBetween(-7, -28, -17, -27).lineBetween(7, -30, 17, -32).lineBetween(7, -28, 17, -27);
      }
      const art = this.add.container(0, 0, [g]);
      let spr: PhaserNS.GameObjects.Sprite | null = null;
      if (art0) {
        spr = this.add.sprite(0, 0, `cat_${v.agent}`, 0).setScale(SCALE).setOrigin(0.5, FEET_Y / CELL);
        spr.setInteractive(new Phaser.Geom.Rectangle(50, 40, 92, 140), Phaser.Geom.Rectangle.Contains);
        spr.input!.cursor = "pointer";
        spr.on("pointerdown", () => deps.onSelect(v.agent));
        art.add(spr);
      }
      const label = this.add.text(p.x, p.y + 9, prettyName(v.agent), { fontFamily: "system-ui, sans-serif", fontSize: "9px", color: "#3b3350", backgroundColor: "#ffffffcc", padding: { x: 2, y: 1 } }).setOrigin(0.5, 0).setDepth(9500);

      const bubble = this.add.container(0, -72);
      const bubbleBg = this.add.graphics();
      const bubbleText = this.add.text(0, -1, "", { fontFamily: "system-ui, sans-serif", fontSize: "15px", fontStyle: "bold", color: "#3b3350" }).setOrigin(0.5);
      bubble.add([bubbleBg, bubbleText]);
      bubble.setVisible(false);

      box.add([ring, art, bubble]);
      if (!art0) {
        box.setSize(44, 72);
        box.setInteractive({ hitArea: new Phaser.Geom.Rectangle(-22, -70, 44, 76), hitAreaCallback: Phaser.Geom.Rectangle.Contains, useHandCursor: true });
        box.on("pointerdown", () => deps.onSelect(v.agent));
      }
      const pl = this.placeFor(v);
      return { box, art, ring, bubble, bubbleText, bubbleBg, key: `${v.where}:${v.slot}`, kind: "none", walking: false,
        spr, label, ringG, floor: p, perch: art0 ? pl.perch : null, flip: false, mode: "", anim: "" };
    }

    private setBubble(s: Sprite, kind: Bubble): void {
      if (s.kind === kind) return;
      s.kind = kind;
      if (kind === "none") { s.bubble.setVisible(false); return; }
      const label = BUBBLE_TEXT[kind];
      s.bubbleText.setText(label);
      const w = Math.max(30, label.length * 12 + 16), h = 26;
      s.bubbleBg.clear();
      s.bubbleBg.fillStyle(0xffffff, 1).fillRoundedRect(-w / 2, -h / 2 - 2, w, h, 9);
      s.bubbleBg.lineStyle(2.5, OUTLINE, 1).strokeRoundedRect(-w / 2, -h / 2 - 2, w, h, 9);
      s.bubbleBg.fillStyle(0xffffff, 1).fillTriangle(-5, h / 2 - 2, 5, h / 2 - 2, 0, h / 2 + 6);
      s.bubbleBg.lineStyle(2.5, OUTLINE, 1).lineBetween(-5, h / 2 - 2, 0, h / 2 + 6).lineBetween(5, h / 2 - 2, 0, h / 2 + 6);
      s.bubble.setScale(kind === "music" ? 0.7 : 1).setAlpha(kind === "music" ? 0.85 : 1).setVisible(true);
    }

    update(time: number): void {
      const views = deps.model.views(Date.now());
      const selected = deps.selected();
      const beat = Math.floor(time / 2600);
      for (const v of views) {
        let s = this.sprites.get(v.agent);
        if (!s) { s = this.makeCat(v); this.sprites.set(v.agent, s); }
        const key = `${v.where}:${v.slot}`;
        if (key !== s.key) {
          s.key = key;
          const pl = this.placeFor(v);
          s.perch = s.spr ? pl.perch : null;
          const to = toScreen(this.spotFor(v).gx, this.spotFor(v).gy);
          s.flip = to.x < s.box.x - 1 ? true : to.x > s.box.x + 1 ? false : s.flip;
          s.floor = to;
          const dist = Math.hypot(to.x - s.box.x, to.y - s.box.y);
          this.tweens.killTweensOf(s.box);
          s.walking = true;
          this.tweens.add({ targets: s.box, x: to.x, y: to.y, duration: Math.min(2600, Math.max(450, dist * 6)), ease: "Sine.easeInOut",
            onComplete: () => { if (s) s.walking = false; } });
        }
        this.setBubble(s, v.bubble);
        s.ring.setVisible(false);
        if (s.spr) this.updateSpriteCat(s, v, time, beat, selected === v.agent);
        else {
          s.ring.clear().lineStyle(3, 0xf3cb78, 1).strokeEllipse(0, 2, 40, 14).setVisible(selected === v.agent);
          const bob = s.walking ? Math.abs(Math.sin(time * 0.018)) * 5 : v.active ? Math.abs(Math.sin(time * 0.008)) * 1.6 : 0;
          s.art.y = -bob;
          s.label.setPosition(s.box.x, s.box.y + 9);
          s.bubble.y = -72 - (v.bubble === "music" ? Math.sin(time * 0.004) * 2 : 0);
          s.box.setDepth(s.box.y + 1);
        }
      }
    }

    private updateSpriteCat(s: Sprite, v: CatView, time: number, beat: number, selected: boolean): void {
      const spr = s.spr!;
      const cut = !s.walking && s.perch !== null;
      const name = s.walking ? "walk" : animFor(v.state, v.where, v.dept, v.slot, beat);
      const animKey = `${v.agent}_${name}`;
      if (s.anim !== animKey && this.anims.exists(animKey)) { spr.play(animKey); s.anim = animKey; }
      spr.setFlipX(s.walking ? s.flip : false);
      let ox = 0, oy = 0, depth = s.box.y + 1;
      if (cut && s.perch) {
        const at = toScreen(s.perch.at.gx, s.perch.at.gy, s.perch.at.gz);
        ox = at.x - s.floor.x; oy = at.y - s.floor.y;
        depth = toScreen(s.perch.depthAt.gx, s.perch.depthAt.gy).y + s.perch.depthExtra;
      }
      spr.setOrigin(0.5, (cut ? CUT_Y : FEET_Y) / CELL);
      spr.setPosition(ox, oy);
      s.box.setDepth(depth);
      const top = (cut ? CUT_Y - 54 : FEET_Y - 40) * SCALE;       // visible cat height above the anchor
      s.bubble.y = oy - top - 14 - (v.bubble === "music" ? Math.sin(time * 0.004) * 2 : 0);
      s.bubble.x = ox;
      s.label.setPosition(s.box.x + ox, s.box.y + oy + 5);
      s.ringG.setPosition(s.box.x + ox, s.box.y + oy).setVisible(selected);
    }
  };
}

export const GAME_SIZE = { width: CANVAS_W, height: CANVAS_H };
