import type { RouterConfig } from "@nuxt/schema";

/** `usePageScroll` scrolls: it has to be in place before vue-router would do it. */
export default <RouterConfig>{ scrollBehavior: () => false };
