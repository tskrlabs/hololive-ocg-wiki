<script setup lang="ts">
/**
 * The card list: every result, with only the rows near the screen drawn (ADR 0017 D3).
 *
 * Scrolls with the page. Rows are placed by arithmetic (`windowGrid.ts`), so the page has its
 * full height before a single tile is drawn. That is what lets a card close into its own tile:
 * the scroll offset goes back in the same step, with no frame to wait for.
 */
import { gridGeometry } from "~/composables/gridColumns";
import { targetIndex } from "~/composables/useGridRovingFocus";
import { keepPlace, visibleIndexes, visibleRows } from "~/composables/windowGrid";
import type { Card } from "~/types/card";

const props = defineProps<{ cards: Card[]; hasMore: boolean }>();
const emit = defineEmits<{ end: [] }>();

const { density } = useCardDensity();
const { showOriginalInList } = usePreferences();
const decks = useDecks();
const roving = useGridRovingFocus();
const { lastOpenedKey } = useCardMorphState();
const { settled } = usePageScroll();

const box = ref<HTMLElement | null>(null);
/** Kept between visits, so the list that returns has its shape from the first render. */
const width = useState<number>("gridWidth", () => Math.min(window.innerWidth, 1432));
const building = computed(() => decks.currentDeck.value !== null);

const shape = computed(() =>
  gridGeometry(width.value, {
    showsText: density.value === "comfortable",
    showsOriginal: showOriginalInList.value,
    building: building.value,
    compactMobileBonus: true,
  }),
);
const rows = computed(() => Math.ceil(props.cards.length / shape.value.columns));
const height = computed(() => rows.value * shape.value.itemSize);

const range = shallowRef({ first: 0, last: 0 });
/** The tile with keyboard focus stays in the page wherever the reader scrolls to. */
const held = ref<number | null>(null);
const indexes = computed(() =>
  visibleIndexes(range.value, shape.value.columns, props.cards.length, held.value),
);

const top = () => box.value?.getBoundingClientRect().top ?? 0;
const look = () => {
  const next = visibleRows(top(), window.innerHeight, shape.value.itemSize, rows.value);
  const now = range.value;
  if (next.first !== now.first || next.last !== now.last) range.value = next;
  if (props.hasMore && next.last >= rows.value - 4) emit("end");
};
const measure = () => {
  const next = box.value?.clientWidth;
  if (next && next !== width.value) width.value = next;
};

/** Keep the reader's place when the shape changes: a deck opened, a phone turned. */
watch(
  shape,
  (after, before) => {
    const shift = keepPlace(top(), before, after);
    void nextTick(() => {
      if (Math.abs(shift) > 0.5) window.scrollBy({ top: shift, behavior: "instant" });
      look();
    });
  },
  { flush: "pre" },
);
watch([rows, () => props.hasMore], () => void nextTick(look));

useResizeObserver(box, measure);
useEventListener(window, "scroll", look, { passive: true });
useEventListener(window, "resize", look, { passive: true });

const place = (index: number) => {
  const { columns, itemSize, itemSecondarySize } = shape.value;
  const x = (index % columns) * itemSecondarySize;
  const y = Math.floor(index / columns) * itemSize;
  return {
    width: `${itemSecondarySize}px`,
    height: `${itemSize}px`,
    transform: `translate(${x}px, ${y}px)`,
  };
};

const tileAt = (index: number) =>
  box.value?.querySelector<HTMLElement>(`[data-card-index="${index}"]`) ?? null;

/** Move the focus to a tile, drawing it and bringing it on screen first. */
const focusTile = async (index: number) => {
  roving.activeIndex.value = index;
  held.value = index;
  const { columns, itemSize } = shape.value;
  const from = top() + Math.floor(index / columns) * itemSize;
  // Clear of the bar below, and of the hand above it.
  const floor = window.innerHeight - (building.value ? 170 : 90);
  if (from < 12) window.scrollBy({ top: from - 12, behavior: "instant" });
  else if (from + itemSize > floor) {
    window.scrollBy({ top: from + itemSize - floor, behavior: "instant" });
  }
  look();
  await nextTick();
  tileAt(index)?.focus({ preventScroll: true });
};
const onMove = (key: string, from: number) => {
  const next = targetIndex(key, from, shape.value.columns, props.cards.length);
  if (next !== null && next !== from) void focusTile(next);
};
const onFocusIn = (event: FocusEvent) => {
  const index = (event.target as HTMLElement).closest<HTMLElement>("[data-card-index]")?.dataset.cardIndex;
  held.value = index === undefined ? null : Number(index);
};
const onFocusOut = (event: FocusEvent) => {
  if (!box.value?.contains(event.relatedTarget as Node | null)) held.value = null;
};
watch(() => props.cards.length, roving.clampTo);

/** Back from a card: its tile has the focus again, where the eye already is (#48 §6). */
const returnFocus = () => {
  const key = lastOpenedKey.value;
  lastOpenedKey.value = null;
  if (!key) return;
  const index = props.cards.findIndex((card) => card.image_key === key);
  const tile = index < 0 ? null : tileAt(index);
  if (!tile) return;
  const at = tile.getBoundingClientRect();
  if (at.bottom < 0 || at.top > window.innerHeight) return;
  roving.activeIndex.value = index;
  tile.focus({ preventScroll: true });
};

onMounted(async () => {
  measure();
  look();
  await nextTick();
  if (settled()) returnFocus();
});
useNuxtApp().hook("page:finish", async () => {
  if (!box.value) return;
  look();
  await nextTick();
  returnFocus();
});

defineExpose({ element: box });
</script>

<template>
  <div
    ref="box"
    class="grid-box"
    role="list"
    :style="{ height: `${height}px` }"
    data-grid
    @focusin="onFocusIn"
    @focusout="onFocusOut"
  >
    <div
      v-for="index in indexes"
      :key="cards[index]!.image_key"
      class="cell"
      role="listitem"
      :aria-setsize="cards.length"
      :aria-posinset="index + 1"
      :style="place(index)"
    >
      <CardTile
        :card="cards[index]!"
        :index="index"
        :tabbable="roving.isTabbable(index)"
        :building="building"
        @move="onMove"
      />
    </div>
  </div>
</template>

<style scoped>
.grid-box {
  position: relative;
  contain: layout style;
}
.cell {
  position: absolute;
  top: 0;
  left: 0;
}
</style>
