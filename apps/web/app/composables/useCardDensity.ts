/**
 * Tiles with the card's name below them, or art only (ADR 0009 D14, #37).
 *
 * `card-density` is the key the site always used.
 */
import { usePreferences } from "~/composables/usePreferences";

export type CardDensity = "comfortable" | "compact";

/** Does this density draw the text block? The geometry has to know as well as the tile. */
export const showsText = (density: CardDensity): boolean => density === "comfortable";

export const useCardDensity = () => {
  const { density } = usePreferences();
  return { density, isCompact: computed(() => density.value === "compact") };
};
