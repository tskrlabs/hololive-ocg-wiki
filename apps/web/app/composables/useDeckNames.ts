/** A deck's name for the screen, and reading a code out of what someone pasted. */
import { decode } from "~/composables/deckCode";
import type { Deck } from "~/types/deck";

/** Decks made by the first version of the site may have no name at all. */
export const useDeckNames = () => {
  const { t } = useI18n();
  return {
    deckName: (deck: Pick<Deck, "name">): string => deck.name?.trim() || t("deck.untitled"),
  };
};

/**
 * The deck code in a pasted link, a pasted code, or a chat message around either. Null when
 * there is none that opens.
 */
export function codeFromText(text: string): string | null {
  const trimmed = text.trim();
  const candidates = [
    trimmed.split("/deck/").at(-1)?.split(/[?#\s]/)[0],
    ...(trimmed.match(/[A-Za-z0-9+/=%_-]{16,}/g) ?? []),
  ];
  for (const candidate of candidates) {
    if (!candidate) continue;
    // A browser escapes the "=" at the end of a code when it copies the address.
    let code = candidate;
    try {
      code = decodeURIComponent(candidate);
    } catch {
      // Not escaped.
    }
    if (decode(code)) return code;
  }
  return null;
}
