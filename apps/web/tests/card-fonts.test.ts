/**
 * Which characters the idle font load asks for (ADR 0017 D5).
 */
import { describe, expect, it } from "vitest";

import { fontSample } from "../app/composables/cardFonts";
import type { Card } from "../app/types/card";

const card = {
  name: "白上フブキ",
  illustrator: "飯田ぽち。",
  card_sets: ["PRカード"],
  tags: ["#JP"],
  ability_text: "手札",
  arts: [{ name: "狐", effect: "札札" }],
  oshi_skill: { name: "推", effect: "引く" },
} as unknown as Card;

describe("fontSample", () => {
  const sample = fontSample([card], ["Rarity"]);

  it("puts names and labels in the semibold sample and effects in the regular one", () => {
    for (const character of "白上飯狐推R") expect(sample.strong).toContain(character);
    for (const character of "手札引く") expect(sample.regular).toContain(character);
    expect(sample.regular).not.toContain("白");
  });

  it("has each character once, and no whitespace", () => {
    for (const text of [sample.regular, sample.strong]) {
      expect([...text].length).toBe(new Set(text).size);
      expect(text).not.toMatch(/\s/);
    }
  });

  it("copes with a card that has nothing but a name", () => {
    expect(fontSample([{ name: "A" } as unknown as Card], [])).toEqual({ regular: "", strong: "A" });
  });
});
