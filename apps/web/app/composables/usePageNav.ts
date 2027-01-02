/**
 * Going between pages without walking in circles (ADR 0017 D5).
 *
 * The prototype's deck page could not be closed: its button went one step back, and when a card
 * had been opened from the deck, one step back was that card. So:
 *
 * - going to the page you just came from **is** a step back, never a new entry;
 * - closing a page goes back, and with nothing to go back to it goes to the card list. A shared
 *   link opens with no history, and Back there would leave the site.
 */
export const usePageNav = () => {
  const router = useRouter();
  const localePath = useLocalePath();
  const dialogs = useDialogs();

  /** The path of the page before this one, from vue-router's own record of the entry. */
  const previous = (): string | null => {
    const back = (window.history.state as { back?: unknown } | null)?.back;
    return typeof back === "string" ? back : null;
  };

  const open = (to: string, options: { replace?: boolean }) => {
    if (router.currentRoute.value.fullPath === to) return;
    if (!options.replace && previous() === to) return router.back();
    if (options.replace) return void router.replace(to);
    return void router.push(to);
  };

  const go = (to: string, options: { replace?: boolean } = {}) => {
    dialogs.closeThen(() => open(to, options));
  };

  const closePage = () => {
    if (previous()) router.back();
    else void router.replace(localePath("/"));
  };

  return { go, closePage, previous };
};
