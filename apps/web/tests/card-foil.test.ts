/**
 * The foil's rarity table and tilt arithmetic (ADR 0017 D4).
 */
import { describe, expect, it } from "vitest";
import { RARITIES } from "@holo/schema/enums";

import { aimAt, easeAim, FOIL_LEVEL, foilLevel, foilTransforms } from "../app/composables/cardFoil";

describe("foil strength follows rarity", () => {
  it("has a level for every rarity in the contract", () => {
    expect(Object.keys(FOIL_LEVEL).sort()).toEqual([...RARITIES].sort());
  });

  it.each([
    [0, ["C", "U", "OC", "P", "S"]],
    [1, ["R", "SY"]],
    [2, ["RR", "SR", "OSR"]],
    [3, ["UR", "SEC", "OUR", "HR"]],
  ])("level %i", (level, rarities) => {
    for (const rarity of rarities) expect(foilLevel(rarity), rarity).toBe(level);
  });

  it("is off for a code it does not know, rather than undefined", () => {
    expect(foilLevel("XYZ")).toBe(0);
    expect(foilLevel(undefined)).toBe(0);
  });
});

describe("the tilt follows the pointer", () => {
  const box = { left: 100, top: 50, width: 200, height: 280 };

  it("is flat at the centre and full at the corners", () => {
    expect(aimAt(200, 190, box)).toEqual({ x: 0, y: 0 });
    expect(aimAt(300, 330, box)).toEqual({ x: 1, y: 1 });
  });

  it("stays at full when a drag leaves the card", () => {
    expect(aimAt(5000, -5000, box)).toEqual({ x: 1, y: -1 });
  });

  it("is flat for a card with no size, not NaN", () => {
    expect(aimAt(10, 10, { left: 0, top: 0, width: 0, height: 0 })).toEqual({ x: 0, y: 0 });
  });

  it("reaches its target, so the frame loop ends", () => {
    let aim = { x: -1, y: 1 };
    let frames = 0;
    let settled = false;
    while (!settled && frames++ < 200) ({ aim, settled } = easeAim(aim, { x: 0, y: 0 }));
    expect(settled).toBe(true);
    expect(frames).toBeLessThan(60);
  });

  it("turns the near edge toward the pointer, and writes no negative zero", () => {
    expect(foilTransforms({ x: 1, y: 0 }).card).toContain("rotateX(0.00deg) rotateY(11.00deg)");
    expect(foilTransforms({ x: 0, y: 1 }).card).toContain("rotateX(-11.00deg)");
  });
});
