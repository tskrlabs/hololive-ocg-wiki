/**
 * A card's URL, and opening it (ADR 0009 D6, ADR 0017 D2).
 *
 * One card, one page, one URL: `/{locale}/card/{set}/{stem}`. The list used to open a dialog
 * over itself and push that URL, so the same address had two presentations.
 */
import type { Card } from "~/types/card";

/** The `{set}/{stem}` a path names, or null if it is not a card URL. */
export function cardKeyFromPath(path: string): string | null {
  // The locale prefix is always there: the i18n strategy is `prefix`.
  const match = /^\/[^/]+\/card\/([^/]+)\/([^/?#]+)\/?$/.exec(path);
  return match ? `${match[1]}/${match[2]}` : null;
}

export const useCardRoute = () => {
  const localePath = useLocalePath();
  const { go } = usePageNav();
  const { preview } = useCardMorphState();

  const cardPath = (imageKey: string): string => localePath(`/card/${imageKey}`);

  /**
   * Open a card that is already on the screen.
   *
   * The card goes along, so its page is drawn before anything is fetched. List responses leave
   * out the Q&A and nothing else.
   */
  const openCard = (card: Card, options: { replace?: boolean } = {}) => {
    preview.value = card;
    go(cardPath(card.image_key), options);
  };

  return { cardPath, openCard };
};
