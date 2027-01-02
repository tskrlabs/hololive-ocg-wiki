<script setup lang="ts">
/**
 * The card control: + and ×4, then − 2 + (ADR 0017 D6).
 *
 * In the card's own colour. Lightness is fixed, so the white on it always passes. On a tile it
 * sits on the card's lower edge, and the box around it swallows a near miss: on an iPhone a tap
 * beside a small button goes to the nearest link, which is the card behind it.
 */
import { Minus, Plus } from "lucide-vue-next";

import { quickAmount } from "~/composables/copyRules";
import { sectionForCardType } from "~/composables/deckSections";
import type { Card } from "~/types/card";

const props = defineProps<{
  card: Card;
  /** In a row of text and not over a picture. */
  inline?: boolean;
}>();

const decks = useDecks();
const editor = useDeckEditor();
const dialogs = useDialogs();
const { tintOf, limits } = useLook();

const count = computed(() => editor.countOf(props.card));
const over = computed(() => editor.isOver(props.card));
const quick = computed(() => quickAmount(props.card, decks.currentDeck.value, limits.value));
const full = computed(() => {
  const section = sectionForCardType(props.card.card_type_code);
  const deck = decks.currentDeck.value;
  return !!section && !!deck && deck[section.field].length >= section.limit;
});
const who = computed(
  () => `${props.card.name ?? ""} ${props.card.card_number} ${props.card.rarity_code}`.trim(),
);
const style = computed(() => {
  const [hue, chroma] = tintOf(props.card.image_key);
  return { "--a": hue, "--c": Math.min(0.13, chroma / 1000) };
});

const openAmount = () => {
  useState<Card | null>("amountCard").value = props.card;
  dialogs.open("amount", props.card.image_key);
};
</script>

<template>
  <div class="control" :class="{ inline }" :style="style" data-pill @click.prevent.stop>
    <div class="pill">
      <template v-if="count === 0">
        <button type="button" :aria-label="`${$t('deck.addOne')}: ${who}`" @click="editor.add(card)">
          <Plus :stroke-width="2.8" aria-hidden="true" />
        </button>
        <button
          v-if="quick"
          type="button"
          :aria-label="`${$t('deck.addMany', { count: quick })}: ${who}`"
          @click="editor.setCount(card, quick)"
        >
          ×{{ quick }}
        </button>
      </template>
      <template v-else>
        <button
          type="button"
          :aria-label="`${$t('deck.removeOne')}: ${who}`"
          @click="editor.add(card, -1)"
        >
          <Minus :stroke-width="2.8" aria-hidden="true" />
        </button>
        <button
          type="button"
          class="number"
          :aria-label="`${$t('deck.chooseAmount', { count })}: ${who}${over ? `. ${$t('deck.overLimit')}` : ''}`"
          @click="openAmount"
        >
          <b :key="count">{{ count }}</b>
        </button>
        <button
          type="button"
          :aria-label="`${$t('deck.addOne')}: ${who}`"
          :aria-disabled="full || undefined"
          @click="editor.add(card)"
        >
          <Plus :stroke-width="2.8" aria-hidden="true" />
        </button>
        <LimitLabel v-if="over && !inline" :limit="editor.limitOf(card)" />
      </template>
    </div>
  </div>
</template>

<style scoped>
.control {
  --tone: oklch(0.38 var(--c) var(--a));
  position: absolute;
  z-index: 2;
  right: 0;
  bottom: -26px;
  left: 0;
  display: flex;
  justify-content: center;
  padding: 6px 0;
  pointer-events: none;
}
.control.inline {
  position: relative;
  bottom: auto;
  justify-content: flex-start;
  padding: 0;
}
.pill {
  position: relative;
  display: flex;
  color: #fff;
  pointer-events: auto;
  isolation: isolate;
  touch-action: manipulation;
}
.pill::before {
  content: "";
  position: absolute;
  z-index: -1;
  inset: 2px 0;
  border-radius: 99px;
  background: var(--tone);
  box-shadow: 0 0 0 2px var(--background), 0 4px 14px rgb(0 0 0 / 0.3);
}
/* The near miss. */
.pill::after {
  content: "";
  position: absolute;
  z-index: -2;
  inset: -8px -10px;
}
.pill > button {
  display: grid;
  place-items: center;
  min-width: 46px;
  height: 46px;
  border-radius: 99px;
  font-size: 15px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.pill > button + button {
  box-shadow: -1px 0 0 #ffffff38;
}
.pill > button:hover {
  background: radial-gradient(closest-side, #fff3 80%, #0000 82%);
}
.pill > button:active > * {
  transform: scale(0.8);
}
.pill > button[aria-disabled="true"] {
  color: #ffffffb8;
}
.pill svg {
  width: 20px;
  height: 20px;
}
.pill :focus-visible {
  outline-color: #fff;
  outline-offset: -5px;
}
.number {
  font-size: 18px !important;
}
.number > b {
  display: inline-block;
  font-weight: 800;
}
[data-motion="full"] .number > b {
  animation: pill-pop 0.24s cubic-bezier(0.2, 0.8, 0.2, 1);
}
@keyframes pill-pop {
  from { transform: scale(1.5); }
}
</style>
