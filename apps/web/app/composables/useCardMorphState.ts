/**
 * What the card morph shares with the components around it (ADR 0017).
 *
 * `useState` because the plugin that writes these and the tile, page and art that read them are
 * in different trees, and the tile unmounts halfway through.
 */
import type { Card } from "~/types/card";

export const useCardMorphState = () => ({
  /** A card is travelling. The foil waits for it: two moves at once read as a stumble. */
  moving: useState<boolean>("cardMorphing", () => false),

  /**
   * The card as the list already had it, to draw at once while the full one loads (D3).
   *
   * Without it the page would wait for a request before it could appear at all, and a card
   * cannot grow out of a tile into a page that is not there yet.
   */
  preview: useState<Card | null>("cardPreview", () => null),

  /** The `image_key` whose tile gets keyboard focus back when its page closes (#48 §6). */
  lastOpenedKey: useState<string | null>("cardFocusReturnKey", () => null),
});
