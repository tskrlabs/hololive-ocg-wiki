/**
 * Runs the card morph around navigations between the list and a card (ADR 0017 D2).
 *
 * Nuxt has a view-transition switch of its own (`app.viewTransition`). It is not used: it
 * animates every route change, skips reduced motion and browsers without the feature
 * entirely, and finishes at `page:finish`, which is before the grid has its scroll offset
 * back, so a card would shrink into the wrong tile.
 */

import {
  isNavigationFailure,
  NavigationFailureType,
  type NavigationGuardWithThis,
} from "vue-router";

import {
  dialogArt,
  morphKind,
  morphMode,
  passTapsThrough,
  runMorph,
} from "~/composables/cardMorph";
import { cardKeyFromPath, isOverlayEntry } from "~/composables/useCardRoute";
import type { Card, Locales } from "~/types/card";

export default defineNuxtPlugin(() => {
  const router = useRouter();
  const { moving, openingKey, lastOpenedKey, preview } = useCardMorphState();
  const scrollMemory = useGridScrollMemory();
  const cardQuery = useCardQuery();
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  passTapsThrough();

  /** The history entry a back or forward is landing on, until that navigation ends. */
  let popped: { overlay: boolean; uaTransition: boolean } | null = null;

  // ⚠️ Capture phase. vue-router's own `popstate` listener is older than this one, and its
  // guards can run before a later bubble listener is called; capture goes first.
  window.addEventListener(
    "popstate",
    (event) => {
      popped = {
        overlay: isOverlayEntry(event.state),
        uaTransition: event.hasUAVisualTransition === true,
      };
    },
    { capture: true },
  );

  const guard: NavigationGuardWithThis<undefined> = (to, from) => {
    const fromKey = cardKeyFromPath(from.path);
    const toKey = cardKeyFromPath(to.path);
    const kind = morphKind({
      fromKey,
      toKey,
      toOverlay: popped ? popped.overlay : openingKey.value === toKey,
      dialogShown: fromKey !== null && dialogArt(fromKey) !== null,
    });
    if (!kind) return;

    const key = (kind === "open" ? toKey : fromKey)!;

    // Forward reaches a card without a click, so nothing has noted where the grid was or
    // which tile gets focus back. Both are true for a click too; doing it here covers each.
    if (kind === "open") {
      scrollMemory.remember(
        document.querySelector<HTMLElement>(".scroller"),
        cardQuery.cards.value.length,
      );
      lastOpenedKey.value = key;

      // ⚠️ A card that has to be fetched does not morph. The screen is frozen while the page
      // changes, and a request can take seconds. The dialog opens when the answer is here.
      // A click always has its card; forward usually finds it in the list.
      const locale = to.path.split("/")[1]!;
      const inMemory = (card: Card | null | undefined) =>
        card?.image_key === key && card.locale === locale;
      if (!inMemory(preview.value)) {
        preview.value = cardQuery.cards.value.find(inMemory) ?? null;
      }
      if (!preview.value && !cardQuery.hasCardByKey(key, locale as Locales)) return;
    }

    const mode = morphMode({
      uaTransition: popped?.uaTransition ?? false,
      reducedMotion: reducedMotion.matches,
      viewTransitions: typeof document.startViewTransition === "function",
    });

    return new Promise<void>((resolve) => {
      moving.value = true;
      void runMorph({
        kind,
        key,
        mode,
        navigate: resolve,
        // With no cards there is no grid to wait for: the list is fetching or has failed.
        listSettled: () =>
          cardQuery.cards.value.length === 0
          || (document.querySelector(".scroller a[href]") !== null
            && !scrollMemory.isPending()),
      }).finally(() => {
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

  const done = () => {
    popped = null;
    openingKey.value = null;
  };
  router.afterEach((_to, _from, failure) => {
    // ⚠️ A cancelled navigation was replaced by a newer one, and these describe the newer
    // one. Every tile click produces a pair: `NuxtLink` starts its own push before the tile's
    // handler starts the real one.
    if (isNavigationFailure(failure, NavigationFailureType.cancelled)) return;
    done();
  });
  router.onError(done);
});
