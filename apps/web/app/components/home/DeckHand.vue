<script setup lang="ts">
/**
 * The open deck, held like a hand of cards above the bar (ADR 0017 D6).
 *
 * Every different card with its number, on a curve: flat in the middle and falling at the ends.
 * They all fit on a computer. On a phone the curve turns as you swipe, and cards go behind the
 * bar at both ends.
 *
 * A tap lifts a card and opens a small menu above it. A menu and not a gesture: dragging a card
 * out would be hidden, and too close to a swipe. The same card again opens its page.
 */
import { ChevronRight, Trash2 } from "lucide-vue-next";

import type { Card } from "~/types/card";

const decks = useDecks();
const editor = useDeckEditor();
const dialogs = useDialogs();
const { calm } = useCalm();
const { cardPath, openCard } = useCardRoute();
const { groups } = useDeckGroups(() => decks.currentDeck.value);

const entries = computed(() =>
  groups.value.flatMap((group, g) =>
    group.cards.map(({ card, count }, i) => ({ card, count, gap: g > 0 && i === 0 })),
  ),
);

const hand = ref<HTMLElement | null>(null);
const wheel = ref(false);
/** Step between cards, half the width of the curve, and how far its ends fall and turn. */
const curve = reactive({ step: 46, half: 300, drop: 0, turn: 0 });
const low = ref(false);

const size = () => {
  const box = hand.value;
  const bar = document.querySelector<HTMLElement>("[data-bar]");
  const count = entries.value.length;
  if (!box || !bar || !count) return;
  const half = bar.offsetWidth / 2;
  const gaps = entries.value.filter((entry) => entry.gap).length;
  const fit = Math.min(46, (half * 2 - 150) / Math.max(1, count - 1 + 0.25 * gaps));
  // A finger needs more of a card than a mouse does.
  wheel.value = fit < (window.matchMedia("(hover: none)").matches ? 44 : 24);
  const part = wheel.value ? 1 : Math.min(1, ((count - 1) * fit) / 2 / half);
  curve.step = wheel.value ? 46 : fit;
  curve.half = wheel.value ? half - 14 : half;
  curve.drop = wheel.value ? 88 : part > 0.05 ? Math.min(13, count * 1.2) / part ** 2.4 : 0;
  curve.turn = wheel.value ? 20 : Math.min(12, count * 1.1) / Math.max(0.2, part);
};

/** Put every card on the curve for where the hand is scrolled to. */
const bend = () => {
  const box = hand.value;
  if (!box?.clientWidth) return;
  const center = box.scrollLeft + box.clientWidth / 2;
  for (const item of box.children as unknown as HTMLElement[]) {
    const card = item.firstElementChild as HTMLElement;
    const x = Math.max(-1.1, Math.min(1.1, (item.offsetLeft + item.offsetWidth / 2 - center) / curve.half));
    card.style.transform =
      `translateY(${(Math.abs(x) ** 2.4 * curve.drop).toFixed(2)}px) rotate(${(x * curve.turn).toFixed(2)}deg)`;
    card.style.opacity =
      wheel.value && Math.abs(x) > 0.8 ? String(Math.max(0, (0.9 - Math.abs(x)) * 10)) : "";
  }
  place();
};

/** While the results' title passes behind the hand, the hand ducks, so it can be read. */
const duck = () => {
  const box = hand.value;
  const title = document.querySelector<HTMLElement>("[data-results] header");
  const bar = document.querySelector<HTMLElement>("[data-bar]");
  if (!box?.children.length || !title || !bar) return;
  const top = bar.getBoundingClientRect().top;
  const at = title.firstElementChild!.getBoundingClientRect();
  const end = (title.children[1] ?? title.firstElementChild!).getBoundingClientRect().right;
  const left = Math.max(0, box.children[0]!.getBoundingClientRect().left - 20);
  low.value = !held.value && at.bottom > top - 54 && at.top < top && end > left;
};

let frame = 0;
const onScroll = () => {
  frame ||= requestAnimationFrame(() => {
    frame = 0;
    bend();
  });
};
const arrange = async () => {
  // The hand appears with its first card, so there is nothing to measure before that.
  await nextTick();
  size();
  await nextTick();
  bend();
  duck();
};
watch(entries, arrange);
onMounted(arrange);
useEventListener(window, "resize", arrange);
useEventListener(window, "scroll", duck, { passive: true });
onBeforeUnmount(() => cancelAnimationFrame(frame));

const itemOf = (key: string) =>
  hand.value?.querySelector<HTMLElement>(`[data-hand-card="${CSS.escape(key)}"]`) ?? null;
const bringToMiddle = (key: string) => {
  const box = hand.value;
  const item = itemOf(key);
  if (!box || !item || !wheel.value) return;
  box.scrollTo({
    left: item.offsetLeft - box.clientWidth / 2 + item.offsetWidth / 2,
    behavior: calm.value ? "instant" : "smooth",
  });
};

/** A card just added comes into view, and its number hops. */
watch(
  () => Object.fromEntries(entries.value.map(({ card, count }) => [card.image_key, count])),
  async (after, before) => {
    const changed = Object.keys(after).find((key) => after[key] !== before[key]);
    if (!changed) return;
    await nextTick();
    if (held.value !== changed) bringToMiddle(changed);
    if (!calm.value) {
      itemOf(changed)
        ?.querySelector("b")
        ?.animate?.([{ transform: "scale(1.7)" }, { transform: "none" }], { duration: 260 });
    }
  },
);

/* --------------------------------------------------------- a card held up */

const held = computed(() =>
  dialogs.current.value?.name === "held" ? (dialogs.current.value.arg ?? null) : null,
);
const heldCard = computed<Card | null>(
  () => entries.value.find(({ card }) => card.image_key === held.value)?.card ?? null,
);
const menu = ref<HTMLElement | null>(null);
const at = reactive({ left: "8px", bottom: "160px", tip: "50%" });

/** The menu stays above its card. */
const place = () => {
  const item = held.value && itemOf(held.value);
  const bar = document.querySelector<HTMLElement>("[data-bar]");
  if (!item || !menu.value || !bar) return;
  const box = item.getBoundingClientRect();
  const x = box.left + box.width / 2;
  const width = menu.value.offsetWidth;
  const left = Math.max(8, Math.min(window.innerWidth - 8 - width, x - width / 2));
  at.left = `${left}px`;
  at.bottom = `${window.innerHeight - bar.getBoundingClientRect().top + 80}px`;
  at.tip = `${Math.max(18, Math.min(width - 18, x - left))}px`;
};
let opener: HTMLElement | null = null;
watch(heldCard, async (card, before) => {
  if (!card) {
    // The last copy is gone, or the menu was closed.
    if (held.value) dialogs.close();
    if (before && opener?.isConnected) opener.focus({ preventScroll: true });
    duck();
    return;
  }
  if (before?.image_key === card.image_key) return;
  opener = itemOf(card.image_key);
  bringToMiddle(card.image_key);
  await nextTick();
  place();
  duck();
  menu.value?.focus({ preventScroll: true });
});

/**
 * The card under the finger when it came down.
 *
 * If the page scrolls in the instant of a tap, WebKit sends the click to the box around the
 * cards and the tap is lost. A swipe ends in `pointercancel` and is never a tap.
 */
let pressed: string | null = null;
/** A tap on the empty part above the cards is meant for what shows through it. */
const passOn = ({ clientX, clientY }: MouseEvent) => {
  document
    .elementsFromPoint(clientX, clientY)
    .find((element) => !hand.value?.contains(element))
    ?.closest<HTMLElement>("a, button")
    ?.click();
};
const onPress = (event: PointerEvent) => {
  pressed = (event.target as Element).closest<HTMLElement>("[data-hand-card]")?.dataset.handCard ?? null;
};
const onTap = (event: MouseEvent) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  const key =
    (event.target as Element).closest<HTMLElement>("[data-hand-card]")?.dataset.handCard ?? pressed;
  pressed = null;
  const entry = entries.value.find(({ card }) => card.image_key === key);
  if (!entry) return event.target === hand.value ? passOn(event) : undefined;
  event.preventDefault();
  if (held.value === key) openCard(entry.card);
  else dialogs.open("held", key!);
};

/** A press anywhere else puts the card back, and does nothing else. */
useEventListener(
  window,
  "click",
  (event: MouseEvent) => {
    if (!held.value) return;
    const target = event.target as Element;
    if (target.closest("[data-held], [data-hand], [data-toast]")) return;
    event.preventDefault();
    event.stopPropagation();
    dialogs.close();
  },
  { capture: true },
);
useEventListener(window, "keydown", (event: KeyboardEvent) => {
  if (event.key !== "Escape" || !held.value) return;
  event.preventDefault();
  dialogs.close();
});
const openHeld = (event: MouseEvent) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || !heldCard.value) return;
  event.preventDefault();
  openCard(heldCard.value);
};
</script>

<template>
  <div
    v-if="entries.length"
    ref="hand"
    class="hand"
    :class="{ wheel, low }"
    :style="{ '--step': `${curve.step}px`, '--half': `${curve.half}px` }"
    data-hand
    @scroll.passive="onScroll"
    @pointerdown="onPress"
    @pointercancel="pressed = null"
    @click="onTap"
  >
    <a
      v-for="{ card, count, gap } in entries"
      :key="card.image_key"
      :href="cardPath(card.image_key)"
      :class="{ gap, up: held === card.image_key }"
      :data-hand-card="card.image_key"
      :aria-label="`${card.name ?? ''} ${card.card_number}, ${count}${editor.isOver(card) ? `, ${$t('deck.overLimit')}` : ''}`"
      aria-haspopup="dialog"
    >
      <span class="held-card">
        <CardThumb :card="card" eager />
        <b :class="{ over: editor.isOver(card) }">
          <IconWarning v-if="editor.isOver(card)" />{{ count }}
        </b>
      </span>
    </a>
  </div>

  <Teleport to="body">
    <div
      v-if="heldCard"
      ref="menu"
      class="menu"
      role="dialog"
      tabindex="-1"
      :aria-label="`${heldCard.name ?? ''} ${heldCard.card_number}`"
      :style="{ left: at.left, bottom: at.bottom, '--tip': at.tip }"
      data-held
    >
      <div class="flex items-center justify-between">
        <CardPill :card="heldCard" inline />
        <button
          type="button"
          class="icon-btn"
          :aria-label="$t('deck.removeAllCopies', { name: heldCard.name ?? heldCard.card_number })"
          :title="$t('deck.removeAllCopies', { name: heldCard.name ?? heldCard.card_number })"
          @click="editor.setCount(heldCard, 0)"
        >
          <Trash2 aria-hidden="true" />
        </button>
      </div>
      <a :href="cardPath(heldCard.image_key)" class="menu-name" @click="openHeld">
        <span>
          <b>{{ heldCard.name }}</b>
          <small>
            {{ heldCard.card_number }} {{ heldCard.rarity_code }}
            <LimitLabel v-if="editor.isOver(heldCard)" :limit="editor.limitOf(heldCard)" inline />
          </small>
        </span>
        <ChevronRight class="size-5 shrink-0" aria-hidden="true" />
      </a>
    </div>
  </Teleport>
</template>

<style scoped>
/* Taller than it looks, so nothing is cut when a card turns or lifts. Its lower edge is behind
   the bar, and fades out, so no line shows through the glass. */
.hand {
  --hand-card: 74px;
  position: relative;
  left: 50%;
  display: flex;
  justify-content: safe center;
  width: 100vw;
  height: 118px;
  margin-bottom: -26px;
  padding: 40px 0 0;
  overflow: auto hidden;
  overscroll-behavior-x: contain;
  scrollbar-width: none;
  /* Up and down scrolls the page, wherever the finger starts. */
  touch-action: pan-x pan-y;
  /* Only the cards take a tap. What is behind the empty parts stays reachable. */
  pointer-events: none;
  translate: -50% 0;
  -webkit-mask-image: linear-gradient(#000 calc(100% - 24px), #0000 calc(100% - 3px));
  mask-image: linear-gradient(#000 calc(100% - 24px), #0000 calc(100% - 3px));
}
.hand::-webkit-scrollbar {
  display: none;
}
/* ⚠️ Safari on an iPhone does not scroll a box that takes no presses, not even by its children,
   and no test browser shows that. So this one takes them, and `passOn` hands on the rest. */
.hand.wheel:not(.low) {
  pointer-events: auto;
}
.hand.wheel {
  justify-content: flex-start;
  padding-inline: calc(50vw - var(--half) * 0.52);
}
.hand > a {
  position: relative;
  flex: none;
  width: var(--step);
  height: 72px;
  border-radius: 6px;
  outline: 0;
  pointer-events: auto;
}
.hand > a.gap {
  margin-left: calc(var(--step) * 0.25);
}
.held-card {
  position: absolute;
  top: 0;
  left: calc(50% - var(--hand-card) / 2);
  width: var(--hand-card);
  transform-origin: 50% 100%;
  transition: translate 0.2s cubic-bezier(0.2, 0.8, 0.2, 1);
}
.wheel .held-card {
  transform-origin: 50% 60%;
  will-change: transform;
}
.hand :deep(.art) {
  box-shadow: 0 0 0 2px var(--background);
}
.hand > a:focus-visible {
  z-index: 2;
}
.hand > a:focus-visible .held-card {
  border-radius: 6px;
  outline: 2px solid var(--foreground);
  outline-offset: 3px;
  translate: 0 -16px;
}
@media (hover: hover) {
  .hand > a:hover {
    z-index: 2;
  }
  .hand > a:hover .held-card {
    translate: 0 -16px;
  }
}
.hand > a.up {
  z-index: 3;
}
.hand > a.up .held-card {
  translate: 0 -24px;
}
.held-card > b {
  position: absolute;
  z-index: 1;
  top: 4px;
  left: 4px;
  min-width: 23px;
  padding: 0 5px;
  border-radius: 99px;
  background: #15131a;
  color: #fff;
  font-size: 12.5px;
  line-height: 21px;
  text-align: center;
}
.held-card > b.over {
  --mark: #fff;
  background: #fff;
  box-shadow: 0 0 0 2px #16131c;
  color: #16131c;
}
.hand.low .held-card {
  translate: 0 44px;
}
.hand.low > a {
  pointer-events: none;
}

.menu {
  position: fixed;
  z-index: 45;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 4px;
  width: 236px;
  padding: 8px;
  border: 1px solid var(--border-strong);
  border-radius: 18px;
  outline: 0;
  background: var(--card);
  box-shadow: 0 20px 60px rgb(0 0 0 / 0.35);
}
.menu::after {
  content: "";
  position: absolute;
  bottom: -8px;
  left: var(--tip);
  width: 14px;
  height: 14px;
  margin-left: -7px;
  border: solid var(--border-strong);
  border-width: 0 1px 1px 0;
  background: var(--card);
  rotate: 45deg;
}
.menu-name {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 48px;
  padding: 4px 6px 4px 10px;
  border-radius: 12px;
  line-height: 1.25;
}
.menu-name:hover {
  background: var(--accent);
}
.menu-name > span {
  flex: 1;
  min-width: 0;
}
.menu-name :is(b, small) {
  display: block;
  overflow-wrap: anywhere;
}
.menu-name b {
  font-size: 14px;
}
.menu-name small {
  color: var(--muted-foreground);
  font-size: 12px;
}
@media (max-width: 767px) {
  .hand {
    --hand-card: 72px;
    height: 116px;
  }
}
</style>
