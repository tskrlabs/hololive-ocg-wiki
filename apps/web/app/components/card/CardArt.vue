<script setup lang="ts">
/**
 * The opened card: foil, tilt, breath and depth (ADR 0017 D4).
 *
 * Mouse: the card tilts toward the pointer and the foil slides under the light. Touch: the same
 * from a sideways drag, while up and down still scrolls and two fingers still zoom. Without
 * either, one pass of light when the card opens, and a shine that follows the scroll where CSS
 * can do that (`card-effects.css`).
 *
 * The foil layers are made when the card opens and stay. Made on the first drag, they cost one
 * frame of 250 ms.
 */
import { foilLevel } from "~/composables/cardFoil";

const props = defineProps<{
  src: string;
  alt: string;
  /** `image_key`, so the morph can find this card's art. */
  cardKey: string;
  rarity?: string | null;
}>();

const level = computed(() => foilLevel(props.rarity));
const { moving } = useCardMorphState();
const { calm } = useCalm();
const { depthArt } = usePreferences();
const { depthLine } = useLook();
const { imageBaseUrl } = useRuntimeConfig().public;

const frame = ref<HTMLElement | null>(null);
const face = ref<HTMLElement | null>(null);
const holo = ref<HTMLElement | null>(null);
const glare = ref<HTMLElement | null>(null);
const front = ref<HTMLElement | null>(null);
const { lit, follow, release, rest } = useFoil({ frame, face, holo, glare, front });

/**
 * The reader has pinched in. A sideways drag then moves around the zoomed page, so the foil
 * gives it up; otherwise the card's edges could not be reached.
 */
const zoomed = ref(false);
const onZoom = () => {
  zoomed.value = (window.visualViewport?.scale ?? 1) > 1.01;
};

function onPointerMove(event: PointerEvent) {
  if (moving.value || calm.value || !event.isPrimary) return;
  if (zoomed.value && event.pointerType !== "mouse") return;
  follow(event.clientX, event.clientY);
}

/** A mouse hovers after its button is up; a finger does not. */
function onPointerUp(event: PointerEvent) {
  if (event.pointerType !== "mouse") release();
}

let sweepTimer: ReturnType<typeof setTimeout> | undefined;

/** One pass of light as the card settles, so a phone shows the foil without being touched. */
function sweep() {
  if (level.value === 0 || lit.value || calm.value) return;
  const options = { duration: 1100, easing: "ease-in-out" };
  holo.value?.animate?.(
    [
      { opacity: 0, transform: "translate3d(-18%, -12%, 0)" },
      { opacity: "var(--foil-holo)", offset: 0.5 },
      { opacity: 0, transform: "translate3d(18%, 12%, 0)" },
    ],
    options,
  );
  glare.value?.animate?.(
    [
      { opacity: 0, transform: "translate3d(-40%, -30%, 0)" },
      { opacity: "var(--foil-glare)", offset: 0.5 },
      { opacity: 0, transform: "translate3d(40%, 30%, 0)" },
    ],
    options,
  );
}

const queueSweep = (delay: number) => {
  clearTimeout(sweepTimer);
  sweepTimer = setTimeout(sweep, delay);
};

onMounted(() => {
  onZoom();
  window.visualViewport?.addEventListener("resize", onZoom);
  if (!moving.value) queueSweep(300);
});
watch(moving, (now) => { if (!now) queueSweep(0); });
watch(calm, (still) => { if (still) rest(); });

onBeforeUnmount(() => {
  window.visualViewport?.removeEventListener("resize", onZoom);
  clearTimeout(sweepTimer);
});

/* Depth art: two pictures, asked for only when such a card is open and its plain art is there.
   Shown when both have arrived. If one is missing, the card simply stays as it is. */
const artReady = ref(false);
const loaded = reactive({ b: false, f: false });
const line = computed(() => depthLine(props.cardKey));
const wantsDepth = computed(
  () => line.value !== null && depthArt.value && !calm.value && artReady.value && !moving.value,
);
const hasDepth = computed(() => wantsDepth.value && loaded.b && loaded.f);
const layer = (name: "b" | "f") => `${imageBaseUrl}/depth/${props.cardKey}_${name}.webp`;

const failed = ref(false);
watch(
  () => props.src,
  () => {
    failed.value = false;
    artReady.value = false;
    loaded.b = loaded.f = false;
  },
);
</script>

<template>
  <div
    ref="frame"
    class="card-art"
    :class="{ zoomed }"
    :data-card-hero="cardKey"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="release"
    @pointerleave="release"
  >
    <div class="card-breath">
      <div ref="face" class="card-face" :class="{ lit }" :data-foil="level">
        <!--
          Eager and decoded in step, unlike a tile. It is the subject of the page and nearly
          always in memory already, and a fade-in here would land on top of the morph.
        -->
        <img
          v-if="!failed"
          :src="src"
          :alt="alt"
          width="400"
          height="559"
          decoding="sync"
          fetchpriority="high"
          @load="artReady = true"
          @error="failed = true"
        />
        <span
          v-else
          class="absolute inset-0 flex items-center justify-center p-2 text-center break-all text-muted-foreground"
        >
          {{ alt }}
        </span>

        <span
          v-if="wantsDepth"
          class="card-depth"
          :class="{ invisible: !hasDepth }"
          :style="{ '--depth-line': `${line}%` }"
          :data-depth="hasDepth ? 'on' : 'loading'"
          aria-hidden="true"
        >
          <img :src="layer('b')" alt="" @load="loaded.b = true" />
          <img ref="front" class="front" :src="layer('f')" alt="" @load="loaded.f = true" />
        </span>

        <i v-if="level > 0" ref="holo" class="foil-holo" aria-hidden="true" />
        <i ref="glare" class="foil-glare" aria-hidden="true" />
      </div>
    </div>
  </div>
</template>
