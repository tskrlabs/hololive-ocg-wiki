/**
 * The foil on an opened card: how strong it is, and how it follows a pointer (ADR 0017 D4).
 *
 * Plain functions, so the rarity table and the tilt arithmetic are tested without a browser.
 * `useFoil` has the frame loop, and the components have the elements.
 */

import type { RarityCode } from "@holo/schema/enums";

/** 0 is no foil, 3 is the full foil of a secret rare. */
export type FoilLevel = 0 | 1 | 2 | 3;

/**
 * Foil strength per rarity.
 *
 * A full `Record` rather than a lookup with a default, so a rarity added to the contract is
 * a type error here instead of a card that silently has no foil. `HR` was once missing from
 * a hand-written union in exactly that way (ADR 0001).
 *
 * `P`, `S` and `OC` are 0 because one code covers both plain and foil printings, and showing
 * foil on a plain card is the worse mistake.
 */
export const FOIL_LEVEL: Record<RarityCode, FoilLevel> = {
  C: 0,
  U: 0,
  OC: 0,
  P: 0,
  S: 0,
  R: 1,
  SY: 1,
  RR: 2,
  SR: 2,
  OSR: 2,
  UR: 3,
  SEC: 3,
  OUR: 3,
  HR: 3,
};

/** The data is fetched at runtime, so an unknown code must still answer. */
export function foilLevel(rarity: string | null | undefined): FoilLevel {
  return FOIL_LEVEL[rarity as RarityCode] ?? 0;
}

/** A pointer position over the card: -1 to 1 on both axes, 0 at the centre. */
export interface Aim {
  x: number;
  y: number;
}

/** Largest tilt, in degrees. Past about 12 the text on the card stops being readable. */
export const MAX_TILT = 11;

const clampUnit = (value: number) => Math.max(-1, Math.min(1, value));

/** Where a pointer is on the card. Clamped, because a drag can leave the card's edge. */
export function aimAt(
  clientX: number,
  clientY: number,
  box: { left: number; top: number; width: number; height: number },
): Aim {
  if (box.width <= 0 || box.height <= 0) return { x: 0, y: 0 };
  return {
    x: clampUnit((clientX - box.left - box.width / 2) / (box.width / 2)),
    y: clampUnit((clientY - box.top - box.height / 2) / (box.height / 2)),
  };
}

/** One frame of easing toward the target, and whether it has arrived. */
export function easeAim(current: Aim, target: Aim): { aim: Aim; settled: boolean } {
  const aim = {
    x: current.x + (target.x - current.x) * 0.16,
    y: current.y + (target.y - current.y) * 0.16,
  };
  const left = Math.abs(target.x - aim.x) + Math.abs(target.y - aim.y);
  return { aim, settled: left <= 0.002 };
}

/**
 * The three transforms for an aim.
 *
 * The foil layers are larger than the card and slide under it. Their gradients never change,
 * so a frame costs the compositor a move and the page no repaint.
 */
export function foilTransforms(
  { x, y }: Aim,
  maxTilt: number = MAX_TILT,
): { card: string; holo: string; glare: string } {
  const n = (value: number) => (Object.is(value, -0) ? 0 : value).toFixed(2);
  return {
    card: `perspective(800px) rotateX(${n(-y * maxTilt)}deg) rotateY(${n(x * maxTilt)}deg)`,
    holo: `translate3d(${n(x * 16)}%, ${n(y * 13)}%, 0)`,
    glare: `translate3d(${n(x * 24)}%, ${n(y * 24)}%, 0)`,
  };
}
