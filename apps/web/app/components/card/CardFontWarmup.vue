<script setup lang="ts">
/**
 * Gets the card view's fonts ready while the page is idle (ADR 0017 D5).
 *
 * Opening a card used to be the first use of a font: 118 to 231 KB in 2 to 6 files for the
 * first card in every language but Chinese, and a stall while the browser prepared them,
 * just as the card starts to move.
 *
 * This draws one of each character the cards on the first screen use, out of sight. Real
 * elements rather than `document.fonts.load()`, which would fetch a slice from every family
 * that has the character, where the page only needs the first one in the stack. The sample
 * stays in the page because a browser may drop a font nothing uses.
 */
import { fontSample, type FontSample } from "~/composables/cardFonts";

/** About one phone screen. More would spend data on cards nobody has scrolled to. */
const CARDS = 6;

const LABELS = [
  "fields.cardType",
  "fields.rarity",
  "fields.set",
  "fields.tags",
  "fields.color",
  "fields.hp",
  "fields.life",
  "fields.bloomLevel",
  "fields.batonTouchCount",
  "fields.ability",
  "fields.arts",
  "fields.extra",
  "fields.oshiSkill",
  "fields.spOshiSkill",
  "fields.illustrator",
  "Same Number Cards",
  "Official Site",
  "Close",
];

const { locale, t } = useI18n();
const { cards } = useCardQuery();

const sample = shallowRef<FontSample | null>(null);

/** Safari has no `requestIdleCallback`; by this long after the cards arrive it is quiet. */
const whenIdle = (run: () => void): (() => void) => {
  if (typeof requestIdleCallback === "function") {
    const handle = requestIdleCallback(run, { timeout: 4000 });
    return () => cancelIdleCallback(handle);
  }
  const handle = setTimeout(run, 1500);
  return () => clearTimeout(handle);
};

/** Someone who asked their browser to save data gets the fonts when they need them. */
const savesData = () =>
  (navigator as { connection?: { saveData?: boolean } }).connection?.saveData === true;

// Once per language, from the first cards that arrive in it.
let warmed: string | null = null;
let cancel = () => {};

watch(
  () => cards.value[0]?.locale,
  (cardLocale) => {
    if (!cardLocale || cardLocale !== locale.value || warmed === cardLocale) return;
    if (savesData()) return;
    cancel();
    cancel = whenIdle(() => {
      warmed = cardLocale;
      sample.value = fontSample(
        cards.value.slice(0, CARDS),
        LABELS.map((key) => t(key)),
      );
    });
  },
  { immediate: true },
);

onBeforeUnmount(() => cancel());
</script>

<template>
  <div v-if="sample" class="sr-only" aria-hidden="true" inert data-font-warmup>
    <p>{{ sample.regular }}</p>
    <p class="font-semibold">{{ sample.strong }}</p>
  </div>
</template>
