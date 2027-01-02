<script setup lang="ts">
/** Card numbers over their limit. A note: nothing was stopped, and nothing will be. */
import { DECK_RULES_URL } from "~/composables/siteLinks";
import type { Card } from "~/types/card";
import type { Deck } from "~/types/deck";

const props = defineProps<{ deck: Deck; cards: { card: Card }[] }>();
const editor = useDeckEditor();
const over = computed(() =>
  editor.problems(props.deck).map((problem) => ({
    ...problem,
    name: props.cards.find(({ card }) => card.card_number === problem.cardNumber)?.card.name ?? "",
  })),
);
</script>

<template>
  <div v-if="over.length" class="warning" role="note" data-over-limit>
    <b><IconWarning />{{ $t("deck.overLimit") }}</b>
    <span v-for="item in over" :key="item.cardNumber">
      {{ item.name }} {{ item.cardNumber }}:
      {{ $t("deck.copiesAllowed", { count: item.copies, limit: item.limit }) }}
    </span>
    <a :href="DECK_RULES_URL" target="_blank" rel="noopener noreferrer" class="text-link">
      {{ $t("deck.officialRules") }}
    </a>
  </div>
</template>

<style scoped>
.warning {
  --mark: var(--card);
  display: grid;
  gap: 4px;
  margin: 12px 0;
  padding: 12px 16px;
  border: 2px solid var(--foreground);
  border-radius: 14px;
  background: var(--card);
}
</style>
