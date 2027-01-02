/**
 * The card colours, the newest set and the copy limits, from `/api/spotlight` and
 * `/api/card-tints` (ADR 0017).
 *
 * ⚠️ **Every reader must work without them.** They are published by the card update, so they can
 * be missing, older than the cards, or late. No colour is the neutral one, no newest set is no
 * row, no limit is 4, and nothing waits for them to draw a card.
 */

import type { CardTints, Spotlight } from "@holo/schema";
import type { CopyLimits } from "~/composables/copyRules";

/** `[hue, chroma, hue, chroma]`, chroma in thousandths. */
export type Tint = readonly [number, number, number, number];

/** The site's own colour, for a card that has none yet. */
export const NEUTRAL_TINT: Tint = [348, 90, 268, 80];

// Module state, not `useState`: 3,337 entries nobody mutates, and a deep proxy over them would
// cost more than drawing the list.
const spotlight = shallowRef<Spotlight | null>(null);
const tints = shallowRef<CardTints["tints"]>({});
let loading: Promise<void> | null = null;

export const useLook = () => {
  const load = () =>
    (loading ??= (async () => {
      // Separately: the small one decides what the top of the page is.
      const late = $fetch<CardTints>("/api/card-tints")
        .then((found) => { tints.value = found.tints ?? {}; })
        .catch(() => {});
      await $fetch<Spotlight>("/api/spotlight")
        .then((found) => { spotlight.value = found; })
        .catch(() => { spotlight.value = { generated_at: "" }; });
      await late;
    })());

  const tintOf = (imageKey: string | null | undefined): Tint =>
    (imageKey ? (tints.value?.[imageKey] as Tint | undefined) : undefined) ?? NEUTRAL_TINT;

  return {
    load,
    spotlight,
    tintOf,
    /** Undefined until it is known whether there is one. */
    featured: computed(() => (spotlight.value ? (spotlight.value.featured ?? null) : undefined)),
    limits: computed<CopyLimits>(() => spotlight.value?.copy_limits ?? {}),
    depthLine: (imageKey: string): number | null => spotlight.value?.depth?.[imageKey] ?? null,
  };
};

/** For tests. */
export const setLook = (next: { spotlight?: Spotlight | null; tints?: CardTints["tints"] }) => {
  spotlight.value = next.spotlight ?? null;
  tints.value = next.tints ?? {};
  loading = null;
};
