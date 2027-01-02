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

/**
 * Go on scrolling while the page is still too short for where it was: a card's versions and Q&A
 * may have to be fetched again. Ends when it arrives, after 3 s, or as soon as the reader does
 * anything, because from then on the place is theirs.
 */
let stopFollowing = () => {};
function follow(top: number) {
  const theirs = ["pointerdown", "wheel", "keydown", "touchstart"] as const;
  const grown = new ResizeObserver(() => {
    window.scrollTo({ top, behavior: "instant" });
    if (window.scrollY >= top - 1) stopFollowing();
  });
  const timer = setTimeout(() => stopFollowing(), 3000);
  stopFollowing = () => {
    clearTimeout(timer);
    grown.disconnect();
    for (const type of theirs) window.removeEventListener(type, stopFollowing, true);
    stopFollowing = () => {};
  };
  for (const type of theirs) window.addEventListener(type, stopFollowing, true);
  grown.observe(document.body);
}

const position = (): number =>
  Number((window.history.state as { position?: unknown } | null)?.position ?? 0);

export const usePageScroll = () => {
  const pending = useState<number | null>("pageScrollPending", () => null);

  return {
    /** Nothing is waiting to be put back. */
    settled: () => pending.value === null,

    /** Called as a navigation is about to change the page. */
    leave: () => {
      stopFollowing();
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
      const top = pending.value;
      window.scrollTo({ top, behavior: "instant" });
      if (window.scrollY < top - 1) follow(top);
      pending.value = null;
      // The browser reports a scroll with the next frame, and the card list must know now.
      window.dispatchEvent(new Event("scroll"));
    },

    start: () => {
      at = position();
    },
  };
};
