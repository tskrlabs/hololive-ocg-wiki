/**
 * Where each page was scrolled to, and putting it back (ADR 0017 D3).
 *
 * The document scrolls now, so this is one rule for every page: Back returns to where you were,
 * and a new page starts at the top. Kept per history entry, so the same page visited twice has
 * two places.
 *
 * ⚠️ vue-router can do this itself, one frame later. There is no frame while a card shrinks back
 * into its tile, so the page has to be in place before the picture of it is taken.
 */

/** Scroll offsets by vue-router's position of the entry. */
const places = new Map<number, number>();
let at = 0;

const position = (): number =>
  Number((window.history.state as { position?: unknown } | null)?.position ?? 0);

export const usePageScroll = () => {
  const pending = useState<number | null>("pageScrollPending", () => null);

  return {
    /** Nothing is waiting to be put back. */
    settled: () => pending.value === null,

    /** Called as a navigation is about to change the page. */
    leave: () => {
      places.set(at, window.scrollY);
    },

    /** Called when the address has changed and the page has not. */
    arrive: (back: boolean) => {
      at = position();
      pending.value = back ? (places.get(at) ?? 0) : 0;
    },

    /** Called once the new page is in the document. */
    settle: () => {
      if (pending.value === null) return;
      window.scrollTo({ top: pending.value, behavior: "instant" });
      pending.value = null;
      // The browser reports a scroll with the next frame, and the card list must know now.
      window.dispatchEvent(new Event("scroll"));
    },

    start: () => {
      at = position();
    },
  };
};
