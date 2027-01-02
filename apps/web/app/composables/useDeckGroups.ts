/**
 * A deck's cards in the order a player thinks of them: oshi, debut, 1st, 2nd, spot, support,
 * cheer, and last the ones that could not be found.
 */
import type { Card } from "~/types/card";
import type { Deck } from "~/types/deck";
import { sectionForCardType } from "~/composables/deckSections";

export type GroupKey =
  | "oshi" | "debut" | "first" | "second" | "spot" | "support" | "cheer" | "lost";

const ORDER: readonly GroupKey[] = [
  "oshi", "debut", "first", "second", "spot", "support", "cheer", "lost",
];

export interface DeckGroup {
  key: GroupKey;
  name: string;
  count: number;
  cards: { card: Card; count: number }[];
}

export function groupOf(card: Pick<Card, "card_type_code" | "bloom_level_code">): GroupKey {
  const section = sectionForCardType(card.card_type_code)?.key;
  if (section === "oshi") return "oshi";
  if (section === "yell") return "cheer";
  return card.bloom_level_code ?? "support";
}

export const useDeckGroups = (deck: () => Deck | null) => {
  const { t } = useI18n();
  const refs = () =>
    deck() ? [...deck()!.oshiCardIds, ...deck()!.mainCardIds, ...deck()!.yellCardIds] : [];
  const { deckCards, unresolvedCards, isLoading } = useDeckCards(refs);

  const nameOf = (key: GroupKey): string => {
    if (key === "oshi") return t("Oshi");
    if (key === "support") return t("deck.support");
    if (key === "cheer") return t("cardTypes.supportCheer");
    if (key === "lost") return t("deck.migration.unresolvedTitle");
    return t(`bloomLevel.${key}`);
  };

  const groups = computed<DeckGroup[]>(() => {
    const found = new Map<GroupKey, { card: Card; count: number }[]>();
    for (const entry of deckCards.value) {
      const key = groupOf(entry.card);
      found.set(key, [...(found.get(key) ?? []), entry]);
    }
    return ORDER.filter((key) => found.has(key)).map((key) => {
      const cards = found.get(key)!;
      return { key, name: nameOf(key), cards, count: cards.reduce((n, c) => n + c.count, 0) };
    });
  });

  const oshi = computed(() => groups.value.find((g) => g.key === "oshi")?.cards[0]?.card ?? null);
  /** The whole deck as text, one line per card, to paste into a chat. */
  const asText = (name: string, author?: string): string =>
    [
      author ? `${name} / ${author}` : name,
      ...groups.value.flatMap((group) => [
        "",
        `${group.name} (${group.count})`,
        ...group.cards.map(({ card, count }) => `${count} ${card.card_number} ${card.name ?? ""}`),
      ]),
      ...(unresolvedCards.value.length
        ? ["", nameOf("lost"), ...unresolvedCards.value.map((c) => `${c.count} ${c.cardNumber ?? c.originalId}`)]
        : []),
    ].join("\n");

  return { groups, oshi, unresolvedCards, isLoading, asText, nameOf };
};
