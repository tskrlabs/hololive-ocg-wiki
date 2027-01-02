<script setup lang="ts">
/** The card's own control, with words: how many are in which deck, and what the limit is. */
import { Trash2 } from "lucide-vue-next";

import type { Card } from "~/types/card";

const props = defineProps<{ card: Card }>();
const { t } = useI18n();
const decks = useDecks();
const editor = useDeckEditor();
const { deckName } = useDeckNames();

const count = computed(() => editor.countOf(props.card));
const note = computed(() => {
  const limit = editor.limitOf(props.card);
  const other = editor.otherArt(props.card);
  const deck = decks.currentDeck.value;
  if (!deck) return t("deck.startsNew");
  if (editor.isOver(props.card)) return editor.overNote(props.card, count.value + other);
  const many = Number.isFinite(limit);
  if (other > 0) {
    return many
      ? t("deck.withOtherArt", { count: count.value + other, limit })
      : t("deck.moreOtherArt", { count: other });
  }
  if (count.value > 0) {
    return many
      ? t("deck.inDeckOf", { count: count.value, limit, name: deckName(deck) })
      : t("deck.inDeck", { count: count.value, name: deckName(deck) });
  }
  if (limit === 1) return t("deck.limitedToOne");
  return many ? "" : t("deck.noLimit");
});
</script>

<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-2.5">
    <CardPill :card="card" inline />
    <button
      v-if="count > 0"
      type="button"
      class="icon-btn"
      :aria-label="$t('deck.removeAllCopies', { name: card.name ?? card.card_number })"
      :title="$t('deck.removeAllCopies', { name: card.name ?? card.card_number })"
      @click="editor.setCount(card, 0)"
    >
      <Trash2 aria-hidden="true" />
    </button>
    <LimitLabel v-if="editor.isOver(card)" :limit="editor.limitOf(card)" inline />
    <span
      class="text-[13px]"
      :class="editor.isOver(card) ? 'font-bold' : 'text-muted-foreground'"
      data-deck-note
    >
      {{ note }}
    </span>
  </div>
</template>
