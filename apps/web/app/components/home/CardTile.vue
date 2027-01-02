<script setup lang="ts">
/**
 * One card in the list: art, name, number and rarity, and the control while a deck is open.
 *
 * ⚠️ The heights below are `gridColumns.ts`'s. The grid places rows by arithmetic and cannot
 * measure a tile, so the two change together.
 */
import type { Card } from "~/types/card";

const props = defineProps<{ card: Card; index: number; tabbable: boolean; building: boolean }>();
const emit = defineEmits<{ move: [key: string, index: number] }>();

const { cardPath, openCard } = useCardRoute();
const { density } = useCardDensity();
const { showOriginalInList } = usePreferences();
const editor = useDeckEditor();
const roving = useGridRovingFocus();

const original = computed(() => (showOriginalInList.value ? props.card.original?.name : undefined));
const count = computed(() => (props.building ? editor.countOf(props.card) : 0));

const open = (event: MouseEvent) => {
  // A new tab or window is the browser's business.
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  roving.activeIndex.value = props.index;
  openCard(props.card);
};

const MOVES = new Set([
  "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End", "PageUp", "PageDown",
]);
const onKey = (event: KeyboardEvent) => {
  // With a modifier an arrow is a browser or system gesture.
  if (event.metaKey || event.ctrlKey || event.altKey || !MOVES.has(event.key)) return;
  event.preventDefault();
  emit("move", event.key, props.index);
};
</script>

<template>
  <div class="tile" :class="{ 'in-deck': count > 0, building }">
    <div class="relative">
      <!-- A real link: a new tab works, and a crawler finds the card pages. -->
      <a
        :href="cardPath(card.image_key)"
        class="block rounded-xl"
        :tabindex="tabbable ? 0 : -1"
        :data-card-index="index"
        :aria-label="`${card.name ?? ''} ${card.card_number} ${card.rarity_code}`"
        @click="open"
        @keydown="onKey"
      >
        <CardThumb :card="card" tilt />
      </a>
      <CardPill v-if="building" :card="card" />
    </div>
    <a
      v-if="density === 'comfortable'"
      :href="cardPath(card.image_key)"
      class="caption"
      tabindex="-1"
      aria-hidden="true"
      @click="open"
    >
      <b :title="card.name">{{ card.name }}</b>
      <span v-if="showOriginalInList" lang="ja">{{ original ?? "\u00a0" }}</span>
      <small>{{ card.card_number }} · {{ card.rarity_code }}</small>
    </a>
  </div>
</template>

<style scoped>
.tile {
  padding: 6px;
}
.in-deck :deep(.art) {
  outline: 3px solid var(--foreground);
  outline-offset: -3px;
}
.caption {
  display: block;
  padding: 9px 2px 4px;
}
.building .caption {
  padding-top: 30px;
}
.caption > * {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.caption > b {
  height: 17px;
  font-size: 13px;
  font-weight: 700;
  line-height: 17px;
}
.caption > span,
.caption > small {
  height: 16px;
  color: var(--muted-foreground);
  font-size: 12px;
  line-height: 16px;
}
.caption > small {
  font-variant-numeric: tabular-nums;
}
</style>
