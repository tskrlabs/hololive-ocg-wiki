/**
 * What the card morph shares with the components around it (ADR 0017).
 *
 * `useState` because the plugin that writes these and the tile, dialog and art that read
 * them are in different trees, and the tile unmounts halfway through.
 */
export const useCardMorphState = () => ({
  /** A card is travelling. The foil waits for it: two moves at once read as a stumble. */
  moving: useState<boolean>("cardMorphing", () => false),

  /** The card a tile click is opening, so its push is told apart from a plain card link. */
  openingKey: useState<string | null>("cardOpeningKey", () => null),

  /** The `image_key` whose tile gets focus back when the dialog closes (#48 §6). */
  lastOpenedKey: useState<string | null>("cardFocusReturnKey", () => null),
});
