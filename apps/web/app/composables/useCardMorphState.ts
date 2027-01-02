/**
 * What the card morph shares with the components around it (ADR 0017).
 *
 * `useState` because the plugin that writes these and the tile, dialog and art that read
 * them are in different trees, and the tile unmounts halfway through.
 */
import type { Card } from "~/types/card";

export const useCardMorphState = () => ({
  /** A card is travelling. The foil waits for it: two moves at once read as a stumble. */
  moving: useState<boolean>("cardMorphing", () => false),

  /** The card a tile click is opening, so its push is told apart from a plain card link. */
  openingKey: useState<string | null>("cardOpeningKey", () => null),

  /**
   * The card as the list already had it, to show while the full one loads (ADR 0017 D3).
   *
   * List responses leave out the Q&A and nothing else, so this is the whole card bar its last
   * block. Without it the dialog waits for a request before it can appear at all, and a card
   * cannot grow out of a tile into a dialog that is not there yet.
   */
  preview: useState<Card | null>("cardPreview", () => null),

  /** The `image_key` whose tile gets focus back when the dialog closes (#48 §6). */
  lastOpenedKey: useState<string | null>("cardFocusReturnKey", () => null),
});
