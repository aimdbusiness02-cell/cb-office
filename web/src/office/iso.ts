// Isometric projection. One grid cell = 64 x 32 px on screen. +gx runs right-down, +gy runs left-down.
export const TW = 64;
export const TH = 32;
export const GRID_W = 18;
export const GRID_H = 12;
export const OX = 400;
export const OY = 100;
export const CANVAS_W = 1000;
export const CANVAS_H = 620;

export interface Pt { x: number; y: number }
export interface Pos { gx: number; gy: number }

export function toScreen(gx: number, gy: number, gz = 0): Pt {
  return { x: OX + ((gx - gy) * TW) / 2, y: OY + ((gx + gy) * TH) / 2 - gz };
}
