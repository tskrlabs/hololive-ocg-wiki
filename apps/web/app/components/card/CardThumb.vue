<script setup lang="ts">
/**
 * A card's picture wherever there are several: a tile, the newest set's row, a deck.
 *
 * `data-card-art` is how the morph finds it. Under a mouse it can tilt and show its foil, like
 * the opened card; the layers exist only while the pointer is on it, so a screen of tiles has
 * one such card and not forty.
 */
import type { Card } from "~/types/card";
import { foilLevel } from "~/composables/cardFoil";

const props = withDefaults(
  defineProps<{
    card: Pick<Card, "image_key" | "card_number" | "name" | "rarity_code">;
    tilt?: boolean;
    eager?: boolean;
  }>(),
  { tilt: false, eager: false },
);

const cardImage = useCardImage();
const { calm } = useCalm();
const { moving } = useCardMorphState();
const level = computed(() => foilLevel(props.card.rarity_code));
const failed = ref(false);
watch(() => props.card.image_key, () => { failed.value = false; });

const frame = ref<HTMLElement | null>(null);
const face = ref<HTMLElement | null>(null);
const holo = ref<HTMLElement | null>(null);
const glare = ref<HTMLElement | null>(null);
const dressed = ref(false);
const { lit, follow, release } = useFoil(
  { frame, face, holo, glare },
  { maxTilt: 9, onRest: () => { dressed.value = false; } },
);

const onMove = (event: PointerEvent) => {
  if (!props.tilt || event.pointerType !== "mouse" || calm.value || moving.value) return;
  dressed.value = true;
  follow(event.clientX, event.clientY);
};
</script>

<template>
  <span ref="frame" class="thumb" @pointermove="onMove" @pointerleave="release">
    <span
      ref="face"
      class="art card-thumb-face"
      :class="{ lit }"
      :data-foil="level"
      :data-card-art="card.image_key"
    >
      <img
        v-if="!failed"
        :src="cardImage(card.image_key)"
        :alt="card.name ?? card.card_number"
        width="400"
        height="559"
        :loading="eager ? 'eager' : 'lazy'"
        decoding="async"
        draggable="false"
        @error="failed = true"
      />
      <!-- Which card it was. The browser's own broken picture says only that one is missing. -->
      <span v-else class="missing">{{ card.name }}<br />{{ card.card_number }}</span>
      <template v-if="dressed">
        <i v-if="level > 0" ref="holo" class="foil-holo" aria-hidden="true" />
        <i ref="glare" class="foil-glare" aria-hidden="true" />
      </template>
    </span>
  </span>
</template>

<style scoped>
.thumb {
  display: block;
}
.missing {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  padding: 6px;
  color: var(--muted-foreground);
  font-size: 12px;
  line-height: 1.3;
  text-align: center;
  overflow-wrap: anywhere;
}
</style>
