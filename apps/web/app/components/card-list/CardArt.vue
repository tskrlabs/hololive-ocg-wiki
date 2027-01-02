<script setup lang="ts">
/**
 * The opened card's art, with its foil (ADR 0017 D4).
 *
 * Mouse: the card tilts toward the pointer and the foil slides under the light. Touch: the
 * same from a sideways drag, while an up or down drag still scrolls. Without either, one
 * pass of light when the card opens, and a shine that follows the scroll where CSS can do
 * that (`card-effects.css`).
 *
 * **Only on the opened card.** The layers are created when the card is used and removed when
 * it comes to rest, so the grid never carries one.
 */
import { aimAt, easeAim, foilLevel, foilTransforms, type Aim } from "~/composables/cardFoil";

const props = defineProps<{
  src: string;
  alt: string;
  /** `image_key`, so the morph can find this card's art among nested dialogs. */
  cardKey: string;
  rarity?: string | null;
}>();

const level = computed(() => foilLevel(props.rarity));
const { moving } = useCardMorphState();

const frame = ref<HTMLElement | null>(null);
const face = ref<HTMLElement | null>(null);
const holo = ref<HTMLElement | null>(null);
const glare = ref<HTMLElement | null>(null);

/** The foil layers exist. */
const dressed = ref(false);
/** A pointer is on the card. */
const lit = ref(false);

/**
 * The reader has pinched in. A sideways drag then moves around the zoomed page, so the foil
 * gives it up; otherwise the card's edges could not be reached.
 */
const zoomed = ref(false);
const onZoom = () => {
  zoomed.value = (window.visualViewport?.scale ?? 1) > 1.01;
};

let aim: Aim = { x: 0, y: 0 };
let target: Aim = { x: 0, y: 0 };
let request = 0;
let sweepTimer: ReturnType<typeof setTimeout> | undefined;
let sweeping = false;

const isCalm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function step() {
  request = 0;
  const next = easeAim(aim, target);
  aim = next.aim;

  const transforms = foilTransforms(aim);
  if (face.value) face.value.style.transform = transforms.card;
  if (holo.value) holo.value.style.transform = transforms.holo;
  if (glare.value) glare.value.style.transform = transforms.glare;

  if (!next.settled) {
    request = requestAnimationFrame(step);
  } else if (!lit.value) {
    rest();
  }
}

/** Take everything off. A flat card costs the page nothing. */
function rest() {
  cancelAnimationFrame(request);
  request = 0;
  aim = { x: 0, y: 0 };
  target = { x: 0, y: 0 };
  face.value?.style.removeProperty("transform");
  if (!sweeping) dressed.value = false;
}

function onPointerMove(event: PointerEvent) {
  if (moving.value || !frame.value || isCalm()) return;
  if (zoomed.value && event.pointerType !== "mouse") return;
  // The frame, not the face: the face is tilted, so its box moves under the pointer and the
  // tilt would chase itself.
  target = aimAt(event.clientX, event.clientY, frame.value.getBoundingClientRect());
  dressed.value = true;
  lit.value = true;
  if (!request) request = requestAnimationFrame(step);
}

function release() {
  if (!lit.value) return;
  lit.value = false;
  target = { x: 0, y: 0 };
  if (!request) request = requestAnimationFrame(step);
}

/** A mouse hovers after its button is up; a finger does not. */
function onPointerUp(event: PointerEvent) {
  if (event.pointerType !== "mouse") release();
}

/** One pass of light as the card settles, so a phone shows the foil without being touched. */
async function sweep() {
  if (level.value === 0 || lit.value || dressed.value || isCalm()) return;
  sweeping = true;
  dressed.value = true;
  await nextTick();

  const options = { duration: 1100, easing: "ease-in-out" };
  const passes = [
    holo.value?.animate?.(
      [
        { opacity: 0, transform: "translate3d(-18%, -12%, 0)" },
        { opacity: "var(--foil-holo)", offset: 0.5 },
        { opacity: 0, transform: "translate3d(18%, 12%, 0)" },
      ],
      options,
    ),
    glare.value?.animate?.(
      [
        { opacity: 0, transform: "translate3d(-40%, -30%, 0)" },
        { opacity: "var(--foil-glare)", offset: 0.5 },
        { opacity: 0, transform: "translate3d(40%, 30%, 0)" },
      ],
      options,
    ),
  ];
  // Rejects when the card closes mid-pass, which is fine.
  await Promise.allSettled(passes.map((pass) => pass?.finished));
  sweeping = false;
  if (!lit.value && !request) dressed.value = false;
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
watch(moving, (now) => {
  if (!now) queueSweep(0);
});

onBeforeUnmount(() => {
  window.visualViewport?.removeEventListener("resize", onZoom);
  clearTimeout(sweepTimer);
  cancelAnimationFrame(request);
});

const failed = ref(false);
watch(() => props.src, () => { failed.value = false; });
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
    <div ref="face" class="card-face" :class="{ lit }" :data-foil="level">
      <!--
        Eager and decoded in step, unlike a tile. This image is the subject of the view and
        nearly always in memory already, and a fade-in here would land on top of the morph.
      -->
      <img
        v-if="!failed"
        :src="src"
        :alt="alt"
        width="400"
        height="559"
        decoding="sync"
        @error="failed = true"
      />
      <span
        v-else
        class="absolute inset-0 flex items-center justify-center p-2 text-center font-mono text-sm break-all text-muted-foreground"
      >
        {{ alt }}
      </span>

      <template v-if="dressed">
        <i v-if="level > 0" ref="holo" class="foil-holo" aria-hidden="true"></i>
        <i ref="glare" class="foil-glare" aria-hidden="true"></i>
      </template>
    </div>
  </div>
</template>
