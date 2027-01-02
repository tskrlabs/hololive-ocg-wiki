import { isNavigationFailure, NavigationFailureType } from "vue-router";

/**
 * Scroll places and dialogs, kept in step with the history (ADR 0017 D5).
 *
 * `enforce: "pre"`, so its guard notes the scroll offset before the card morph's guard can
 * freeze the page.
 */
export default defineNuxtPlugin({
  name: "site-navigation",
  enforce: "pre",
  setup(nuxtApp) {
    const router = useRouter();
    const scroll = usePageScroll();
    const dialogs = useDialogs();
    let popped = false;

    window.history.scrollRestoration = "manual";
    scroll.start();

    window.addEventListener(
      "popstate",
      () => {
        popped = true;
        dialogs.arrived();
      },
      { capture: true },
    );

    /**
     * ⚠️ While a dialog is open, `reka-ui` cancels every `touchmove` on an iPhone so the page
     * behind does not scroll. That also cancels Safari's own back swipe, which is how people
     * close things there. So a finger that came in from the edge is kept from it.
     */
    let fromEdge = false;
    const EDGE = 24;
    window.addEventListener(
      "touchstart",
      (event) => {
        const x = event.touches[0]?.clientX ?? EDGE;
        fromEdge = x < EDGE || x > window.innerWidth - EDGE;
      },
      { capture: true, passive: true },
    );
    window.addEventListener(
      "touchmove",
      (event) => { if (fromEdge) event.stopImmediatePropagation(); },
      { capture: true, passive: true },
    );

    router.beforeEach((to, from) => {
      if (to.path !== from.path) scroll.leave();
    });
    router.afterEach((to, from, failure) => {
      if (failure) {
        // A dialog closed by Back: the history moved and the page did not. A cancelled one was
        // replaced by a newer navigation, which this still describes.
        if (isNavigationFailure(failure, NavigationFailureType.duplicated)) popped = false;
        return;
      }
      // The same page with another `?set_code=` stays where it is.
      if (to.path !== from.path && from.matched.length > 0) scroll.arrive(popped);
      popped = false;
    });
    nuxtApp.hook("page:finish", scroll.settle);
  },
});
