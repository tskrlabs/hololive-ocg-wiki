/**
 * What Nuxt gives every component without an import, for tests that mount one.
 *
 * The site's composables are the real ones: a stand-in would only test the stand-in. Replaced
 * are the router, the network and storage that lasts.
 */
import * as vue from "vue";
import { vi } from "vitest";

import en from "../../i18n/locales/en.json" with { type: "json" };
import type { Card } from "../../app/types/card";

const states = new Map<string, vue.Ref<unknown>>();
export const useState = <T>(key: string, init?: () => T) => {
  if (!states.has(key)) states.set(key, vue.ref(init?.()) as vue.Ref<unknown>);
  return states.get(key) as vue.Ref<T>;
};

export const locale = vue.ref("en");
/** The site's real English, so a test reads what a player reads. */
export const t = (key: string, params: Record<string, unknown> = {}): string => {
  const strings = en as Record<string, unknown>;
  const found = strings[key]
    ?? key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown>)?.[part], strings);
  return typeof found === "string"
    ? found.replace(/\{(\w+)\}/g, (_, name: string) => String(params[name] ?? `{${name}}`))
    : key;
};

export const route = vue.reactive({ path: "/en", fullPath: "/en", query: {} as Record<string, string> });
export const router = {
  currentRoute: vue.ref(route),
  push: vi.fn(),
  replace: vi.fn(),
  back: vi.fn(),
  beforeResolve: vi.fn(() => () => {}),
  afterEach: vi.fn(),
};
export const $fetch = vi.fn(async (_url: string): Promise<unknown> => { throw new Error("offline"); });

const localePath = (to: string | { name: string; params: { code: string } }) =>
  typeof to === "string" ? (to === "/" ? "/en" : `/en${to}`) : `/en/deck/${encodeURIComponent(to.params.code)}`;

Object.assign(globalThis, {
  ...Object.fromEntries(
    [
      "ref", "computed", "reactive", "shallowRef", "watch", "watchEffect", "nextTick", "toRef",
      "onMounted", "onBeforeUnmount", "onUnmounted", "useTemplateRef", "toValue", "useId",
    ].map((name) => [name, (vue as unknown as Record<string, unknown>)[name]]),
  ),
  useState,
  useI18n: () => ({ locale, t, te: (key: string) => t(key) !== key }),
  useLocalePath: () => localePath,
  useRoute: () => route,
  useRouter: () => router,
  useNuxtApp: () => ({ $localePath: localePath, hook: () => () => {} }),
  useRuntimeConfig: () => ({ public: { imageBaseUrl: "https://img.test" } }),
  useEventListener: (target: EventTarget, type: string, listener: EventListener) =>
    target.addEventListener(type, listener),
  useResizeObserver: () => {},
  onNuxtReady: (run: () => void) => run(),
  useSeoMeta: () => {},
  useHead: () => {},
  useAsyncData: async (_key: string, handler: () => Promise<unknown>) => {
    try {
      return { data: vue.ref(await handler()), error: vue.ref(null) };
    } catch (error) {
      return { data: vue.ref(null), error: vue.ref(error) };
    }
  },
  $fetch,
});

// The real ones, by the names Nuxt would give them. Loaded here and not by an `import` at the
// top, because some use `shallowRef` and friends as soon as they are read.
const found = import.meta.glob(
  "../../app/composables/{useCardMorphState,usePreferences,useShowOriginal,useCardDensity,useLook,useLight,useDialogs,useNotice,usePageNav,usePageScroll,useResults,useCardRoute,useDeckEditor,useDeckNames,useGridRovingFocus,useCardQuery,useCopyText,useTranslation,useGameIcon,useCardImage,decks-states,filter-states,gridColumns,notices}.ts",
);
const modules = Object.fromEntries(
  await Promise.all(Object.entries(found).map(async ([path, load]) => [path, await load()])),
) as Record<string, Record<string, unknown>>;
for (const module of Object.values(modules)) Object.assign(globalThis, module);

/** Everything a test may have left behind. */
export function reset() {
  states.clear();
  localStorage.clear();
  sessionStorage.clear();
  window.history.replaceState(null, "", "/en");
  Object.assign(route, { path: "/en", fullPath: "/en", query: {} });
  locale.value = "en";
  for (const mock of [router.push, router.replace, router.back, $fetch]) mock.mockReset();
  $fetch.mockRejectedValue(new Error("offline"));
  (modules["../../app/composables/useLook.ts"]!.setLook as (look: object) => void)({});
  (modules["../../app/composables/useDialogs.ts"]!.resetDialogs as () => void)();
}

export const global = {
  mocks: { $t: t },
  stubs: {
    NuxtLink: { props: ["to"], template: '<a :href="to"><slot /></a>' },
    CardThumb: { props: ["card"], template: '<i :data-card-art="card.image_key" />' },
    CopyText: { props: ["text"], template: '<span class="copy"><slot>{{ text }}</slot></span>' },
  },
};

export const card = (over: Partial<Card> = {}): Card =>
  ({
    id: "1",
    image_key: "hBP01/hBP01-010_C",
    card_number: "hBP01-010",
    name: "Tokino Sora",
    rarity_code: "C",
    card_type_code: "character",
    color_codes: ["white"],
    locale: "en",
    original: { name: "ときのそら" },
    ...over,
  }) as Card;
