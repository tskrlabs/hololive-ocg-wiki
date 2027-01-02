/**
 * Runs the card morph around navigations to and from a card (ADR 0017 D2).
 *
 * Nuxt has a view-transition switch of its own (`app.viewTransition`). It is not used: it
 * animates every route change, skips reduced motion and browsers without the feature entirely,
 * and finishes before the list is scrolled back, so a card would shrink into the wrong tile.
 */

import type { NavigationGuardWithThis } from "vue-router";

import { morphKind, morphMode, passTapsThrough, runMorph } from "~/composables/cardMorph";
import { cardKeyFromPath } from "~/composables/useCardRoute";
import type { Card, Locales } from "~/types/card";

export default defineNuxtPlugin(() => {
  const router = useRouter();
  const { moving, lastOpenedKey, preview } = useCardMorphState();
  const { settled } = usePageScroll();
  const cardQuery = useCardQuery();
  const { calm } = useCalm();

  passTapsThrough();

  /** The browser already slid the old page away, for the navigation under way. */
  let uaTransition = false;

  // ⚠️ Capture phase. vue-router's own `popstate` listener is older than this one, and its
  // guards can run before a later bubble listener is called; capture goes first.
  window.addEventListener(
    "popstate",
    (event) => {
      uaTransition = event.hasUAVisualTransition === true;
    },
    { capture: true },
  );

  const guard: NavigationGuardWithThis<undefined> = (to, from) => {
    const fromKey = cardKeyFromPath(from.path);
    const toKey = cardKeyFromPath(to.path);
    const kind = morphKind({ fromKey, toKey });
    // The first page of a visit has nothing to grow out of.
    if (!kind || from.matched.length === 0) return;

    const key = (kind === "open" ? toKey : fromKey)!;
    if (kind === "open") {
      lastOpenedKey.value = key;

      // ⚠️ A card that has to be fetched does not morph. The screen is frozen while the page
      // changes, and a request can take seconds. Its page opens plainly and fills in.
      const locale = to.path.split("/")[1]!;
      const inMemory = (card: Card | null | undefined) =>
        card?.image_key === key && card.locale === locale;
      if (!inMemory(preview.value)) {
        preview.value = cardQuery.cards.value.find(inMemory) ?? null;
      }
      if (!preview.value && !cardQuery.peekCardByKey(key, locale as Locales)) return;
    }

    const mode = morphMode({
      uaTransition,
      touch: !window.matchMedia("(hover: hover) and (pointer: fine)").matches,
      reducedMotion: calm.value,
      viewTransitions: typeof document.startViewTransition === "function",
    });

    return new Promise<void>((resolve) => {
      moving.value = true;
      void runMorph({ kind, key, mode, navigate: resolve, settled }).finally(() => {
        // A newer morph may have taken over; it clears the attribute and this flag itself.
        if (!document.documentElement.dataset.cardMorph) moving.value = false;
      });
    });
  };

  /**
   * ⚠️ **This must be the last guard to run, so it registers again once the app is idle.**
   *
   * Nuxt's `navigation-repaint` plugin adds a guard at that point, which waits for a frame or
   * 100 ms so a pressed state can paint. Behind this one it would run inside the transition,
   * where no frame ever comes, and every card would open and close 100 ms late. In front of
   * it, it costs the one frame it was meant to.
   */
  const unregister = router.beforeResolve(guard);
  onNuxtReady(() => {
    unregister();
    router.beforeResolve(guard);
  });

  router.afterEach((_to, _from, failure) => {
    if (!failure) uaTransition = false;
  });
});
