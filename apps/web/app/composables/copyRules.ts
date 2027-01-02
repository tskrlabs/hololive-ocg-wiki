/**
 * How many copies of a card a deck may hold, and what the card control offers (ADR 0017 D6).
 *
 * Two kinds of limit, treated differently on purpose. A **section** stops at its size, as it
 * always has: 1, 50 and 20. The **copies of one card number** never stop anything. They are
 * counted across all art of that number, and going over is a note, because players build decks
 * for formats and house rules this site does not know.
 *
 * Plain functions over a `Deck`, like `deckSections.ts`, so the rules are tested without a page.
 */

import type { CardTypeCode } from "@holo/schema/enums";
import { cardNumberOf } from "~/composables/cardRefs";
import { sectionForCardType, type SectionSpec } from "~/composables/deckSections";
import type { Deck } from "~/types/deck";

export const DEFAULT_COPY_LIMIT = 4;

/** Card number to its limit where it is not 4, as `/api/spotlight` sends it. 0 is no limit. */
export type CopyLimits = Readonly<Record<string, number>>;

/** The parts of a card these rules look at. */
export interface RuleCard {
  card_number: string;
  card_type_code: CardTypeCode;
}

/** The official limit for a card number. `Infinity` for cheers and "any number" cards. */
export function copyLimit(card: RuleCard, limits: CopyLimits): number {
  const section = sectionForCardType(card.card_type_code);
  if (section?.key === "oshi") return 1;
  if (section?.key === "yell") return Number.POSITIVE_INFINITY;
  return limitOfNumber(card.card_number, limits);
}

export function limitOfNumber(cardNumber: string, limits: CopyLimits): number {
  const listed = limits[cardNumber];
  if (listed === undefined) return DEFAULT_COPY_LIMIT;
  return listed === 0 ? Number.POSITIVE_INFINITY : listed;
}

/** Copies of a card number in the main deck, whatever art they have. */
export function copiesOfNumber(deck: Deck | null, cardNumber: string): number {
  if (!deck) return 0;
  return deck.mainCardIds.filter((ref) => cardNumberOf(ref) === cardNumber).length;
}

export interface OverLimit {
  cardNumber: string;
  copies: number;
  limit: number;
}

/** Every card number over its limit, in deck order. */
export function overLimit(deck: Deck | null, limits: CopyLimits): OverLimit[] {
  const counts = new Map<string, number>();
  for (const ref of deck?.mainCardIds ?? []) {
    const number = cardNumberOf(ref);
    if (number) counts.set(number, (counts.get(number) ?? 0) + 1);
  }
  return [...counts].flatMap(([cardNumber, copies]) => {
    const limit = limitOfNumber(cardNumber, limits);
    return copies > limit ? [{ cardNumber, copies, limit }] : [];
  });
}

/**
 * The second button on an empty control: fill up in one tap. 0 when it would add nothing more
 * than the + beside it.
 *
 * ×4 and ×20 because that is what decks hold: of 88 recipes counted, half of all cards come as
 * four, and 80 run a single cheer colour twenty times.
 */
export function quickAmount(card: RuleCard, deck: Deck | null, limits: CopyLimits): number {
  const section = sectionForCardType(card.card_type_code);
  if (!section) return 0;
  const limit = copyLimit(card, limits);
  let amount: number;
  if (section.key === "yell") {
    const room = section.limit - (deck?.yellCardIds.length ?? 0);
    amount = room > 0 ? room : section.limit;
  } else if (limit === Number.POSITIVE_INFINITY) {
    amount = DEFAULT_COPY_LIMIT;
  } else {
    amount = limit - copiesOfNumber(deck, card.card_number);
  }
  return amount > 1 ? amount : 0;
}

/** The numbers offered when a player wants an exact amount. */
export function amountChoices(card: RuleCard, limits: CopyLimits): number[] {
  const section = sectionForCardType(card.card_type_code);
  const limit = copyLimit(card, limits);
  if (section?.key === "yell") return [1, 5, 10, 15, 20];
  if (limit === Number.POSITIVE_INFINITY) return [1, 4, 8, 12, 16];
  return Array.from({ length: limit }, (_, i) => i + 1);
}

/**
 * The section with exactly `want` copies of a card, or as many as it has room for.
 *
 * New copies go beside the ones already there, and copies leave from the end, so a deck keeps
 * the order its owner gave it.
 */
export function withCopies(
  deck: Deck,
  section: SectionSpec,
  ref: string,
  want: number,
): { ids: string[]; copies: number } {
  const current = deck[section.field];
  const had = current.filter((id) => id === ref).length;
  // A deck from elsewhere can already be over. Then nothing more fits, and nothing is taken.
  const room = Math.max(0, section.limit - current.length);
  const copies = Math.max(0, Math.min(want, had + room));
  if (copies === had) return { ids: current, copies };

  const ids = [...current];
  if (copies > had) {
    const at = ids.lastIndexOf(ref);
    ids.splice(at < 0 ? ids.length : at + 1, 0, ...Array<string>(copies - had).fill(ref));
  } else {
    for (let i = had; i > copies; i--) ids.splice(ids.lastIndexOf(ref), 1);
  }
  return { ids, copies };
}
