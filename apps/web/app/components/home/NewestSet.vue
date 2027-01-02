<script setup lang="ts">
/**
 * The newest set: its code in large letters, and its rarest cards in a row with real depth
 * (ADR 0017 D4).
 *
 * ⚠️ **Each card carries the perspective in its own transform.** A box that scrolls flattens 3D,
 * and `perspective` on it reaches only its direct children. Moving each card to the middle,
 * applying the perspective there and moving it back gives them all one vanishing point.
 *
 * ⚠️ **One formula for every card, near or far, seen or not.** A switch at a distance is a jump:
 * cards more than four places out were once parked at half size, and on a wide screen that was
 * in view.
 *
 * Nothing here while there is no newest set to show: the list starts at the top then.
 */
import { ChevronLeft, ChevronRight } from "lucide-vue-next";

import type { Card, Locales } from "~/types/card";

const { locale } = useI18n();
const cardQuery = useCardQuery();
const filter = useFilter();
const { cardPath, openCard } = useCardRoute();
const { featured, tintOf } = useLook();
const { shine } = useLight();
const { calm } = useCalm();
const { imageBaseUrl } = useRuntimeConfig().public;

const cards = ref<Card[]>([]);
watch(
  [featured, locale],
  async ([set]) => {
    if (!set) return;
    const found = await cardQuery
      .getCardsByKeys([...set.row], locale.value as Locales)
      .catch(() => [] as Card[]);
    // Kept while another language loads, so the page below does not jump.
    if (found.length) cards.value = found;
  },
  { immediate: true },
);
const name = computed(() => {
  const names = featured.value?.name ?? {};
  return names[locale.value] ?? names.ja ?? "";
});

/* ---------------------------------------------------------------- the row */

const row = ref<HTMLElement | null>(null);
/** Kept for the visit: back from a card, the row is where it was. */
const now = useState<number>("newestSetIndex", () => -1);
const middle = computed(() => cards.value[now.value] ?? null);
const ready = reactive(new Set<number>());

const ramp = (from: number, to: number, value: number) => {
  const part = Math.max(0, Math.min(1, (value - from) / (to - from)));
  return part * part * (3 - 2 * part);
};
const pace = (box: HTMLElement) => {
  const [first, second] = box.children as unknown as HTMLElement[];
  return first && second ? second.offsetLeft - first.offsetLeft : (first?.offsetWidth ?? 1);
};

/** Turn, place and blur every card for where the row is scrolled to. */
const turn = () => {
  const box = row.value;
  if (!box?.clientWidth || !box.children.length) return;
  const width = (box.children[0] as HTMLElement).offsetWidth;
  const step = pace(box);
  // A phone shows one neighbour on each side, so that one takes the full turn.
  const full = window.innerWidth < 768 ? 1 : 2;
  const seen = box.clientWidth / 2 / step + 2.5;
  [...box.children].forEach((item, i) => {
    const x = i * step - box.scrollLeft;
    const away = Math.abs(x / step);
    const link = item.firstElementChild as HTMLElement;
    const soft = item.querySelector<HTMLElement>(".soft");
    if (!soft) return; // The empty place that holds the row open while the cards load.
    if (calm.value) {
      link.style.transform = "";
      link.style.opacity = String(1 - 0.5 * ramp(0.3, 0.8, away));
      return;
    }
    const s = x / step / full;
    const turned = s / (1 + Math.abs(s) ** 4) ** 0.25;
    // Past the full turn it keeps moving back, or it would look larger the further out it is,
    // and a little outward, so the gaps stay even.
    const z = (1 - Math.abs(s) - 0.2 * s * s) * width * 0.39;
    const out = x * (1 + 0.08 * Math.abs(s));
    const scale = 1.02 - 0.1 * Math.min(1, Math.abs(turned));
    link.style.opacity = "";
    (item as HTMLElement).style.zIndex = String(99 - Math.round(away * 10));
    // Only a hint for the browser, and set well before the card can be seen.
    link.classList.toggle("near", away < seen);
    link.style.transform =
      `translateX(${(-x).toFixed(2)}px) perspective(${width * 4}px) `
      + `translateX(${out.toFixed(2)}px) translateZ(${z.toFixed(2)}px) `
      + `rotateY(${(-turned * 28).toFixed(3)}deg) scale(${scale.toFixed(4)})`;
    soft.style.opacity = ready.has(i) ? ramp(1.1, 2, away).toFixed(3) : "0";
  });
};

let frame = 0;
const onScroll = () => {
  frame ||= requestAnimationFrame(() => {
    frame = 0;
    const box = row.value;
    if (!box?.clientWidth) return;
    turn();
    const index = Math.round(box.scrollLeft / pace(box));
    now.value = Math.max(0, Math.min(cards.value.length - 1, index));
  });
};

/**
 * The buttons move the row with an animation of their own, so that where a card is and how far
 * it is turned belong to the same frame. A second press while it moves goes one further.
 */
let ride = 0;
let goal: number | null = null;
const halt = () => {
  cancelAnimationFrame(ride);
  ride = 0;
  goal = null;
  row.value?.style.removeProperty("scroll-snap-type");
};
const slide = (by: number) => {
  const box = row.value;
  if (!box) return;
  const to = Math.max(0, Math.min(cards.value.length - 1, (goal ?? now.value) + by));
  halt();
  if (calm.value) {
    box.scrollTo({ left: to * pace(box), behavior: "instant" });
    return;
  }
  goal = to;
  const from = box.scrollLeft;
  const way = to * pace(box) - from;
  const start = performance.now();
  box.style.scrollSnapType = "none";
  const step = (time: number) => {
    const part = Math.max(0, Math.min(1, (time - start) / 480));
    const eased = part < 0.5 ? 4 * part ** 3 : 1 - (2 - 2 * part) ** 3 / 2;
    box.scrollLeft = from + way * eased;
    turn();
    if (part < 1) ride = requestAnimationFrame(step);
    else halt();
  };
  ride = requestAnimationFrame(step);
};

const center = () => {
  const box = row.value;
  if (!box?.children.length) return;
  if (now.value < 0) now.value = Math.min(3, cards.value.length - 1);
  box.scrollTo({ left: now.value * pace(box), behavior: "instant" });
  turn();
};
onMounted(() => void nextTick(center));
watch(cards, async () => {
  ready.clear();
  await nextTick();
  center();
});
watch(calm, turn);
useResizeObserver(row, () => center());
onBeforeUnmount(() => {
  cancelAnimationFrame(frame);
  cancelAnimationFrame(ride);
});

watch(
  [middle, () => middle.value && tintOf(middle.value.image_key)],
  ([card]) => { if (card) shine(tintOf(card.image_key)); },
  { immediate: true },
);

const softUrl = (key: string) => `${imageBaseUrl}/soft/${key}.webp`;
const onSoft = (index: number) => {
  ready.add(index);
  turn();
};

const open = (event: MouseEvent, card: Card) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  openCard(card);
};

/* ------------------------------------------------------------ moving type */

const letters = ref<HTMLElement[]>([]);
let typeFrame = 0;
/** The letters loosen as the page scrolls away from them. */
const loosen = () => {
  typeFrame ||= requestAnimationFrame(() => {
    typeFrame = 0;
    const part = calm.value ? 0 : Math.min(1, window.scrollY / 620);
    letters.value.forEach((letter, i) => {
      letter.style.transform = part
        ? `translate3d(${(part * (i * 10 - 4)).toFixed(1)}%, ${(part * (i % 2 ? -8 : 8)).toFixed(1)}%, 0) `
          + `rotate(${(part * (i - 2) * 1.5).toFixed(2)}deg)`
        : "";
    });
  });
};
useEventListener(window, "scroll", loosen, { passive: true });
watch(calm, loosen);
onBeforeUnmount(() => cancelAnimationFrame(typeFrame));

const { showResults } = useResults();
const showAll = () => {
  const code = featured.value!.code;
  filter.clear(undefined, true);
  filter.filter.value.setCode = code;
  filter.draftFilter.value.setCode = code;
  showResults();
};
</script>

<template>
  <section v-if="featured" class="newest" :aria-label="$t('newest.title')" data-newest>
    <div class="heading">
      <p class="code" :aria-label="featured.code" role="img">
        <span v-for="(letter, i) in featured.code" :key="i" ref="letters" aria-hidden="true">
          {{ letter }}
        </span>
      </p>
      <p class="about">
        <b>{{ name }}</b>
        {{ $t("newest.count", { count: featured.card_count.toLocaleString(locale) }) }}
        <button type="button" class="text-link inline-flex min-h-11 items-center" @click="showAll">
          {{ $t("newest.showAll") }}
        </button>
      </p>
    </div>

    <ul
      ref="row"
      class="row"
      data-row
      @scroll.passive="onScroll"
      @pointerdown.passive="halt"
      @wheel.passive="halt"
    >
      <li v-for="(card, i) in cards" :key="card.image_key">
        <a
          :href="cardPath(card.image_key)"
          :aria-label="`${card.name ?? ''} ${card.card_number} ${card.rarity_code}`"
          @click="open($event, card)"
          @focus="slide(i - now)"
        >
          <CardThumb :card="card" tilt eager />
          <img class="soft" :src="softUrl(card.image_key)" alt="" draggable="false" @load="onSoft(i)" />
        </a>
      </li>
      <li v-if="!cards.length" aria-hidden="true"><span class="art" /></li>
    </ul>

    <div class="now">
      <button
        type="button"
        class="icon-btn round"
        :aria-label="$t('newest.previous')"
        :disabled="now <= 0"
        @click="slide(-1)"
      >
        <ChevronLeft aria-hidden="true" />
      </button>
      <div>
        <b>{{ middle?.name }}&nbsp;</b>
        <small>{{ middle ? `${middle.card_number} · ${middle.rarity_code}` : "" }}&nbsp;</small>
      </div>
      <button
        type="button"
        class="icon-btn round"
        :aria-label="$t('newest.next')"
        :disabled="now >= cards.length - 1"
        @click="slide(1)"
      >
        <ChevronRight aria-hidden="true" />
      </button>
    </div>
  </section>
</template>

<style scoped>
.newest {
  position: relative;
  padding-bottom: 22px;
}
.heading {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 24px;
  max-width: 1240px;
  margin: 0 auto;
  padding: 10px 32px 0;
}
.code {
  display: flex;
  font-size: clamp(54px, 7.4vw, 108px);
  font-weight: 900;
  font-stretch: 125%;
  line-height: 0.84;
  letter-spacing: -0.045em;
}
.code > span {
  display: inline-block;
}
.about {
  max-width: 300px;
  line-height: 1.4;
}
.about > b {
  display: block;
  font-size: 18px;
}

.row {
  --width: min(280px, 64vw, 40dvh);
  display: flex;
  gap: 14px;
  overflow: auto hidden;
  padding: 46px calc(50% - var(--width) / 2) 52px;
  /* The cards' order on top of each other must stay inside the row. */
  isolation: isolate;
  scroll-snap-type: x mandatory;
  scrollbar-width: none;
}
.row::-webkit-scrollbar {
  display: none;
}
.row > li {
  position: relative;
  flex: none;
  width: var(--width);
  scroll-snap-align: center;
}
.row a {
  position: relative;
  display: block;
  border-radius: 16px;
}
.row .near {
  will-change: transform;
}
.row .near > .soft {
  will-change: opacity;
}
/* Out of focus: a ready-made soft copy over the sharp card. Blurring live lost 9% of frames. */
.soft {
  position: absolute;
  top: -2.86%;
  left: -4%;
  width: 108%;
  max-width: none;
  height: 105.72%;
  opacity: 0;
  pointer-events: none;
}
[data-motion="calm"] .soft {
  display: none;
}

.now {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 48px;
  padding: 0 12px;
}
.now > div {
  width: min(330px, 48vw);
  line-height: 1.3;
  text-align: center;
}
.now b {
  display: block;
  overflow: hidden;
  font-size: 19px;
  font-weight: 800;
  font-stretch: 108%;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.now small {
  color: var(--muted-foreground);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
  .newest {
    padding-bottom: 6px;
  }
  .heading {
    display: block;
    padding: 6px 20px 0;
  }
  .code {
    font-size: 25vw;
  }
  .about {
    max-width: none;
    padding-top: 10px;
  }
  .about > b {
    font-size: 15px;
  }
  .row {
    --width: min(58vw, 38dvh);
    gap: 6px;
    padding-block: 30px 34px;
  }
}
</style>
