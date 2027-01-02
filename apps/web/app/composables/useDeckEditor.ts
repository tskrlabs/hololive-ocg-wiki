/**
 * Changing the open deck from any card, and saying what happened (ADR 0017 D6).
 *
 * The one place the card control, the card page and the deck page go through, so a limit is
 * explained in the same words everywhere. `decks-states.ts` stores; `copyRules.ts` decides; this
 * talks.
 */
import type { Card } from "~/types/card";
import { copiesOfNumber, copyLimit, overLimit } from "~/composables/copyRules";
import { sectionForCardType, type SectionKey } from "~/composables/deckSections";

export const useDeckEditor = () => {
  const { t } = useI18n();
  const decks = useDecks();
  const { show } = useNotice();
  const { limits } = useLook();
  const dialogs = useDialogs();

  const sectionName = (key: SectionKey): string =>
    key === "oshi" ? t("Oshi") : key === "main" ? t("Main Deck") : t("cardTypes.supportCheer");

  const cardName = (card: Card): string => card.name ?? card.card_number;

  const undoAction = () => ({
    label: t("deck.undo"),
    run: () => {
      if (decks.undo()) show(t("deck.undone"));
    },
  });

  const countOf = (card: Card): number =>
    decks.getCardCount(card.image_key, card.card_type_code);

  /** Copies of this card's number with other art, which the limit counts too. */
  const otherArt = (card: Card): number =>
    sectionForCardType(card.card_type_code)?.key === "main"
      ? copiesOfNumber(decks.currentDeck.value, card.card_number) - countOf(card)
      : 0;

  const limitOf = (card: Card): number => copyLimit(card, limits.value);

  const isOver = (card: Card): boolean =>
    sectionForCardType(card.card_type_code)?.key === "main"
    && countOf(card) + otherArt(card) > limitOf(card);

  const overNote = (card: Card, copies: number): string =>
    t("deck.overLimitNote", { count: copies, number: card.card_number, limit: limitOf(card) });

  /** Set the copies of a card, starting a deck when none is open. */
  const setCount = (card: Card, want: number) => {
    const section = sectionForCardType(card.card_type_code);
    if (!section) return;

    const had = countOf(card);
    const deck = decks.currentDeck.value;

    // A deck has one oshi. Refusing is right, and so is offering the swap they meant.
    if (section.key === "oshi" && want > had && deck?.oshiCardIds.length) {
      show(t("deck.sectionFull", { section: `${sectionName("oshi")} (1/1)` }), {
        action: {
          label: t("deck.useThisOne"),
          run: () => {
            decks.updateDeck(deck.id, { oshiCardIds: [card.image_key] });
            show(t("deck.oshiChanged"), { action: undoAction() });
          },
        },
      });
      return;
    }

    const isNew = !deck;
    if (isNew) decks.addDeck(decks.createNewDeck(t("deck.newName")));

    const now = decks.setCopies(card.image_key, section, Math.max(0, want));
    const held = decks.currentDeck.value?.[section.field].length ?? 0;

    if (now < want && want > had) {
      show(
        now > had
          ? t("deck.addedPartial", {
              added: now - had,
              requested: want - had,
              section: sectionName(section.key),
            })
          : t("deck.sectionFull", {
              section: `${sectionName(section.key)} (${held}/${section.limit})`,
            }),
      );
      return;
    }
    if (now > had && isOver(card)) {
      show(overNote(card, now + otherArt(card)));
      return;
    }
    if (isNew) {
      const id = decks.currentId.value!;
      show(t("deck.started"), {
        action: { label: t("deck.nameIt"), run: () => dialogs.open("rename", id) },
      });
      return;
    }
    if (now === 0 && had > 1) {
      show(t("deck.removedAll", { count: had, name: cardName(card) }), { action: undoAction() });
    }
  };

  const add = (card: Card, amount = 1) => setCount(card, countOf(card) + amount);

  const removeRef = (ref: string) => {
    if (decks.removeRef(ref) > 0) show(t("deck.removed"), { action: undoAction() });
  };

  /** Every card number over its limit in a deck, for the note on the deck page. */
  const problems = (deck = decks.currentDeck.value) => overLimit(deck, limits.value);

  return {
    setCount,
    add,
    removeRef,
    countOf,
    otherArt,
    limitOf,
    isOver,
    overNote,
    problems,
    sectionName,
    undoAction,
  };
};
