/**
 * The tilt and the foil of one card, for the opened card and for a tile under the mouse
 * (ADR 0017 D4).
 *
 * Owns the frame loop and nothing else: the component has the elements. Each frame writes
 * transforms, so the browser moves layers and repaints nothing.
 */
import type { Ref } from "vue";
import { aimAt, easeAim, foilTransforms, type Aim } from "~/composables/cardFoil";

interface Layers {
  /** The element whose box the pointer is measured against. It never tilts. */
  frame: Ref<HTMLElement | null>;
  face: Ref<HTMLElement | null>;
  holo: Ref<HTMLElement | null>;
  glare: Ref<HTMLElement | null>;
  /** The character of a depth card, if there is one. */
  front?: Ref<HTMLElement | null>;
}

/** How far a depth card's character leans, in degrees. The cut-outs are checked at this. */
export const MAX_LEAN = 1.5;

export function useFoil(layers: Layers, options: { maxTilt?: number; onRest?: () => void } = {}) {
  /** A pointer is on the card. */
  const lit = ref(false);
  let aim: Aim = { x: 0, y: 0 };
  let target: Aim = { x: 0, y: 0 };
  let request = 0;

  const paint = () => {
    const transforms = foilTransforms(aim, options.maxTilt);
    if (layers.face.value) layers.face.value.style.transform = transforms.card;
    if (layers.holo.value) layers.holo.value.style.transform = transforms.holo;
    if (layers.glare.value) layers.glare.value.style.transform = transforms.glare;
    if (layers.front?.value) {
      layers.front.value.style.transform = `skewX(${(-aim.x * MAX_LEAN).toFixed(3)}deg)`;
    }
  };

  const step = () => {
    request = 0;
    const next = easeAim(aim, target);
    aim = next.aim;
    paint();
    if (!next.settled) request = requestAnimationFrame(step);
    else if (!lit.value) rest();
  };

  /** Flat, at once. */
  const rest = () => {
    cancelAnimationFrame(request);
    request = 0;
    aim = { x: 0, y: 0 };
    target = { x: 0, y: 0 };
    layers.face.value?.style.removeProperty("transform");
    layers.front?.value?.style.removeProperty("transform");
    options.onRest?.();
  };

  const follow = (clientX: number, clientY: number) => {
    if (!layers.frame.value) return;
    target = aimAt(clientX, clientY, layers.frame.value.getBoundingClientRect());
    lit.value = true;
    if (!request) request = requestAnimationFrame(step);
  };

  const release = () => {
    if (!lit.value) return;
    lit.value = false;
    target = { x: 0, y: 0 };
    if (!request) request = requestAnimationFrame(step);
  };

  onBeforeUnmount(() => cancelAnimationFrame(request));
  return { lit, follow, release, rest };
}
