/**
 * Which characters an opened card will need, by font weight (ADR 0017 D5).
 *
 * The CJK faces arrive as about 105 `unicode-range` slices each, so what matters is not the
 * text but the **set of characters** in it: one of each is enough to make the browser fetch
 * and prepare every slice the card view would otherwise wait for.
 */

import type { Card } from "~/types/card";

export interface FontSample {
  /** Body text: effects, illustrators. */
  regular: string;
  /** Names and labels, which the card view sets in semibold. */
  strong: string;
}

const uniqueCharacters = (parts: (string | null | undefined)[]): string =>
  [...new Set(parts.join(""))].filter((character) => character.trim()).sort().join("");

/** @param labels the card view's own words, already translated */
export function fontSample(cards: readonly Card[], labels: readonly string[]): FontSample {
  const regular: (string | null | undefined)[] = [];
  const strong: (string | null | undefined)[] = [...labels];

  for (const card of cards) {
    strong.push(card.name, card.illustrator, ...(card.card_sets ?? []), ...(card.tags ?? []));
    regular.push(card.ability_text, card.extra);
    for (const skill of [
      card.keyword,
      card.oshi_skill,
      card.sp_oshi_skill,
      card.oshi_stage_skill,
      ...(card.arts ?? []),
    ]) {
      strong.push(skill?.name);
      regular.push(skill?.effect);
    }
  }

  return { regular: uniqueCharacters(regular), strong: uniqueCharacters(strong) };
}
