<script setup lang="ts">
/**
 * Two soft lights behind the page, in the colours of the card in front (ADR 0017 D4).
 *
 * Each drifts on a slow loop: sideways and up and down at different speeds, so the path does not
 * repeat for minutes. `transform` and `opacity` only.
 *
 * **One thing on the page moves by itself, never two**, and this decides which: the opened card
 * breathes on its page, and elsewhere the light drifts. Nothing moves while there is something
 * to read: a text page, a card page scrolled to its text, the pointer on that text, selected
 * words, an open dialog, a hidden tab.
 */
import { cardKeyFromPath } from "~/composables/useCardRoute";

const { lights } = useLight();
const { calm } = useCalm();
const { current: dialog } = useDialogs();
const route = useRoute();
const localePath = useLocalePath();

/** Two layers per light, so a new colour can fade in over the old one. */
type Layer = { hue: number; chroma: number };
const layers = reactive<[Layer, Layer][]>([
  [{ hue: 348, chroma: 0.1 }, { hue: 348, chroma: 0.1 }],
  [{ hue: 268, chroma: 0.1 }, { hue: 268, chroma: 0.1 }],
]);
const front = ref(0);
watch(
  lights,
  (now) => {
    if (!now) return;
    const back = front.value === 0 ? 1 : 0;
    now.forEach((light, i) => { layers[i]![back] = light; });
    front.value = back;
  },
  { immediate: true },
);
const style = (layer: Layer) => ({ "--a": layer.hue, "--c": layer.chroma });

const reading = ref(false);
const hidden = ref(false);
let overText = false;

const isCard = computed(() => cardKeyFromPath(route.path) !== null);
const isList = computed(() => route.path === localePath("/"));

const look = () => {
  reading.value = isCard.value
    && (window.scrollY > 60 || overText || !(window.getSelection()?.isCollapsed ?? true));
};
useEventListener(window, "scroll", look, { passive: true });
useEventListener(document, "selectionchange", look);
useEventListener(document, "visibilitychange", () => { hidden.value = document.hidden; });
useEventListener(
  window,
  "pointerover",
  (event: PointerEvent) => {
    if (event.pointerType !== "mouse") return;
    overText = (event.target as Element | null)?.closest?.("[data-reading]") != null;
    look();
  },
  { passive: true },
);

const mover = computed(() => {
  if (calm.value || hidden.value || dialog.value) return "";
  if (isCard.value) return reading.value ? "" : "card";
  return isList.value ? "light" : "";
});
watch(mover, (value) => { document.documentElement.dataset.mover = value; }, { immediate: true });
</script>

<template>
  <div class="lights" aria-hidden="true">
    <div v-for="(pair, i) in layers" :key="i" class="light" :class="i ? 'two' : 'one'">
      <i>
        <b v-for="(layer, n) in pair" :key="n" :class="{ on: front === n }" :style="style(layer)" />
      </i>
    </div>
    <u />
  </div>
</template>

<style scoped>
.lights {
  position: absolute;
  z-index: -1;
  inset: 0 0 auto;
  height: max(900px, 100dvh);
  overflow: hidden;
  pointer-events: none;
}
.light,
.light > i {
  position: absolute;
  inset: 0;
}
.light b {
  --k: oklch(var(--light-1) calc(var(--c) * var(--light-chroma)) var(--a));
  position: absolute;
  left: 50%;
  top: 38%;
  width: max(125vw, 980px);
  height: max(78vw, 900px);
  translate: -50% -50%;
  background: radial-gradient(closest-side, var(--k) 8%, transparent);
  opacity: 0;
  transition: opacity 0.45s ease-out;
}
.light b.on {
  opacity: 1;
}
.two b {
  --k: oklch(var(--light-2) calc(var(--c) * var(--light-chroma)) var(--a));
  width: max(105vw, 760px);
  height: max(64vw, 760px);
  background: radial-gradient(closest-side, var(--k) 6%, transparent);
}
/* Down into the page's own colour. */
.lights > u {
  position: absolute;
  inset: 60% 0 0;
  background: linear-gradient(transparent, var(--background));
}

/* A phone paints the strip behind its clock in the page's plain colour. Without this the light
   would start below it with a hard edge. */
@media (hover: none) {
  .lights::after {
    content: "";
    position: absolute;
    inset: 0 0 auto;
    height: 72px;
    background: linear-gradient(var(--background), transparent);
  }
}

.one {
  transform: translate3d(-20vmin, 0, 0);
}
.two {
  transform: translate3d(26vmin, -10vmin, 0);
}
[data-motion="full"] .light,
[data-motion="full"] .light > i {
  animation: light-x 12.5s -2s ease-in-out infinite alternate paused;
}
[data-motion="full"] .one > i {
  animation: light-y 15.6s -5s ease-in-out infinite alternate paused;
}
[data-motion="full"] .two {
  animation: light-x 13.9s -3s ease-in-out infinite alternate-reverse paused;
}
[data-motion="full"] .two > i {
  animation: light-y 17.9s -9s ease-in-out infinite alternate-reverse paused;
}
[data-mover="light"] .light,
[data-mover="light"] .light > i {
  animation-play-state: running;
}
@keyframes light-x {
  from { transform: translate3d(-38vmin, 0, 0); }
  to { transform: translate3d(38vmin, 0, 0); }
}
@keyframes light-y {
  from { transform: translate3d(0, -17vmin, 0); }
  to { transform: translate3d(0, 17vmin, 0); }
}
</style>
