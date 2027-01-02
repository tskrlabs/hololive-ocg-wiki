/** How many copies a deck may hold, and what the card control offers (ADR 0017 D6). */
import { describe, expect, it } from "vitest";

import {
  amountChoices,
  copiesOfNumber,
  copyLimit,
  overLimit,
  quickAmount,
  withCopies,
} from "../app/composables/copyRules";
import { SECTIONS } from "../app/composables/deckSections";
import type { Deck } from "../app/types/deck";

const A = "hBP01/hBP01-010_C";
const A2 = "hBP01/hBP01-010_P";
const B = "hBP01/hBP01-011_U";
const CHEER = "hY01/hY01-001_C";

const deck = (over: Partial<Deck> = {}): Deck => ({
  id: "d", name: "d", version: "0.9.0", cardRefFormat: "image-key",
  oshiCardIds: [], mainCardIds: [], yellCardIds: [], ...over,
});
const main = SECTIONS.find((s) => s.key === "main")!;
const member = { card_number: "hBP01-010", card_type_code: "character" as const };
const cheer = { card_number: "hY01-001", card_type_code: "supportCheer" as const };
const oshi = { card_number: "hBP01-001", card_type_code: "oshiCharacter" as const };

describe("the limit of a card", () => {
  it("is 4, unless the list says otherwise; 0 there means any number", () => {
    expect(copyLimit(member, {})).toBe(4);
    expect(copyLimit(member, { "hBP01-010": 1 })).toBe(1);
    expect(copyLimit(member, { "hBP01-010": 0 })).toBe(Infinity);
  });

  it("is 1 for the oshi, and none for cheers", () => {
    expect(copyLimit(oshi, {})).toBe(1);
    expect(copyLimit(cheer, {})).toBe(Infinity);
  });
});

describe("counting", () => {
  const five = deck({ mainCardIds: [A, A, A2, A2, A2, B] });

  it("goes by card number, across all its art", () => {
    expect(copiesOfNumber(five, "hBP01-010")).toBe(5);
    expect(overLimit(five, {})).toEqual([{ cardNumber: "hBP01-010", copies: 5, limit: 4 }]);
  });

  it("says nothing about a card that may be there any number of times", () => {
    expect(overLimit(five, { "hBP01-010": 0 })).toEqual([]);
    expect(overLimit(null, {})).toEqual([]);
  });

  it("leaves out a slot whose card is unknown", () => {
    expect(overLimit(deck({ mainCardIds: Array(6).fill("unresolved:99") }), {})).toEqual([]);
  });
});

describe("the one-tap amount", () => {
  it("fills up to the limit, counting other art", () => {
    expect(quickAmount(member, null, {})).toBe(4);
    expect(quickAmount(member, deck({ mainCardIds: [A2] }), {})).toBe(3);
  });

  it("is absent where it would add no more than the + beside it", () => {
    expect(quickAmount(member, deck({ mainCardIds: [A2, A2, A2] }), {})).toBe(0);
    expect(quickAmount(oshi, null, {})).toBe(0);
    expect(quickAmount(member, null, { "hBP01-010": 1 })).toBe(0);
  });

  it("fills the cheer deck with one colour", () => {
    expect(quickAmount(cheer, null, {})).toBe(20);
    expect(quickAmount(cheer, deck({ yellCardIds: Array(18).fill(CHEER) }), {})).toBe(2);
  });

  it("offers the numbers a card can have", () => {
    expect(amountChoices(member, {})).toEqual([1, 2, 3, 4]);
    expect(amountChoices(member, { "hBP01-010": 1 })).toEqual([1]);
    expect(amountChoices(cheer, {})).toEqual([1, 5, 10, 15, 20]);
  });
});

describe("setting an amount", () => {
  it("does not stop at four", () => {
    expect(withCopies(deck(), main, A, 7).copies).toBe(7);
  });

  it("stops at the size of the section, as it always has", () => {
    const nearly = deck({ mainCardIds: Array(48).fill(B) });
    expect(withCopies(nearly, main, A, 4)).toEqual({ ids: [...Array(48).fill(B), A, A], copies: 2 });
  });

  it("adds beside the copies already there and takes from the end", () => {
    const list = deck({ mainCardIds: [A, B, A, B] });
    expect(withCopies(list, main, A, 3).ids).toEqual([A, B, A, A, B]);
    expect(withCopies(list, main, A, 1).ids).toEqual([A, B, B]);
  });

  it("takes nothing out of a deck that came in too large", () => {
    const large = deck({ mainCardIds: Array(60).fill(B) });
    expect(withCopies(large, main, B, 61).copies).toBe(60);
    expect(withCopies(large, main, B, 59).copies).toBe(59);
  });
});
