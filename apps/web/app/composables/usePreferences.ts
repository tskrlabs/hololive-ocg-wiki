/**
 * What the player chose under Display, kept in this browser.
 *
 * Each has a key of its own in `localStorage`. `show-original` and `card-density` are the ones
 * the site always had: a stored choice is kept, and only what an unset one means has changed
 * (ADR 0017 D7).
 */

import type { CardDensity } from "~/composables/useCardDensity";

export type Motion = "auto" | "full" | "calm";
export type DeckView = "auto" | "list" | "pictures";

const stored = (key: string): string | null => {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
};

const store = (key: string, value: string) => {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Private mode or a full disk. The choice holds until the tab closes.
  }
};

/** Has the player ever set this one? */
const chosen = (key: string) => useState<boolean>(`pref-chosen:${key}`, () => stored(key) !== null);

/** A value from a fixed list, and its default when nothing usable is stored. */
function choice<T extends string>(key: string, values: readonly T[], fallback: T) {
  const state = useState<T>(`pref:${key}`, () => {
    const found = stored(key);
    return values.includes(found as T) ? (found as T) : fallback;
  });
  return computed<T>({
    get: () => state.value,
    set: (value) => {
      state.value = value;
      chosen(key).value = true;
      store(key, value);
    },
  });
}

function toggle(key: string, fallback: boolean) {
  const inner = choice(key, ["true", "false"], fallback ? "true" : "false");
  return computed<boolean>({
    get: () => inner.value === "true",
    set: (value) => {
      inner.value = value ? "true" : "false";
    },
  });
}

export const usePreferences = () => ({
  motion: choice<Motion>("motion", ["auto", "full", "calm"], "auto"),
  depthArt: toggle("depth-art", true),
  /** On card pages. */
  showOriginal: toggle("show-original", true),
  /**
   * Under the names in the card list: only for a player who switched it on. New players get the
   * original where there is room to compare, and not as a third line on every tile.
   */
  showOriginalInList: computed(() => {
    // Both read before deciding, or the list would not follow the switch until a reload.
    const on = toggle("show-original", true).value;
    return chosen("show-original").value && on;
  }),
  density: choice<CardDensity>("card-density", ["comfortable", "compact"], "comfortable"),
  deckView: choice<DeckView>("deck-view", ["auto", "list", "pictures"], "auto"),
  handFolded: toggle("hand-folded", false),
});

/**
 * Should things keep still? The system's setting, unless the player chose here.
 *
 * `html[data-motion]` carries the answer to the stylesheet, set by `plugins/look.client.ts`.
 */
export const useCalm = () => {
  const { motion } = usePreferences();
  const system = useState<boolean>("systemCalm", () =>
    window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const calm = computed(() =>
    motion.value === "auto" ? system.value : motion.value === "calm",
  );
  return { calm, system };
};
