/**
 * @vitest-environment happy-dom
 *
 * Which cards the plugin lets morph: only those already in memory (ADR 0017 D3).
 *
 * The screen is frozen while the page changes, so starting a morph for a card that has to be
 * fetched froze it for as long as the request took, up to the 0.7 s limit.
 */
import { ref } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

const KEY = "hBP01/hBP01-006_SEC";
const runMorph = vi.fn(async (context: { navigate: () => void }) => context.navigate());
vi.mock("../app/composables/cardMorph", async (original) => ({
  ...(await original<object>()),
  runMorph,
  passTapsThrough: () => () => {},
}));

const states = new Map<string, unknown>();
const useState = (key: string, init: () => unknown) => {
  if (!states.has(key)) states.set(key, ref(init()));
  return states.get(key);
};
const cards = ref<unknown[]>([]);
const peekCardByKey = vi.fn((): unknown => undefined);
type Guard = (to: { path: string }, from: { path: string; matched: unknown[] }) => unknown;
let guard!: Guard;

Object.assign(globalThis, {
  useState,
  defineNuxtPlugin: (setup: () => void) => setup,
  onNuxtReady: () => {},
  useRouter: () => ({
    beforeResolve: (next: Guard) => { guard = next; return () => {}; },
    afterEach: () => {},
    onError: () => {},
  }),
  usePageScroll: () => ({ settled: () => true }),
  useCalm: () => ({ calm: ref(false) }),
  useCardQuery: () => ({ cards, peekCardByKey }),
});
const { useCardMorphState } = await import("../app/composables/useCardMorphState");
Object.assign(globalThis, { useCardMorphState });
const plugin = (await import("../app/plugins/card-morph.client")).default as unknown as () => void;
plugin();

const forward = (matched: unknown[] = [{}]) => {
  window.dispatchEvent(new PopStateEvent("popstate"));
  return guard({ path: `/en/card/${KEY}` }, { path: "/en", matched });
};

describe("going forward to a card", () => {
  beforeEach(() => {
    runMorph.mockClear();
    peekCardByKey.mockReturnValue(undefined);
    cards.value = [];
    useCardMorphState().preview.value = null;
  });

  it("does not hold the screen for one that has to be fetched", () => {
    expect(forward()).toBeUndefined();
    expect(runMorph).not.toHaveBeenCalled();
  });

  it("morphs one the list has, and shows it from there", async () => {
    const card = { image_key: KEY, locale: "en" };
    cards.value = [card];
    await forward();
    expect(runMorph).toHaveBeenCalledOnce();
    expect(useCardMorphState().preview.value).toEqual(card);
  });

  it("does not use the list's card in another language", () => {
    cards.value = [{ image_key: KEY, locale: "ja" }];
    expect(forward()).toBeUndefined();
  });

  it("morphs one that was opened before", async () => {
    peekCardByKey.mockReturnValue({ image_key: KEY });
    await forward();
    expect(runMorph).toHaveBeenCalledOnce();
  });

  it("has nothing to grow out of on the first page of a visit", () => {
    cards.value = [{ image_key: KEY, locale: "en" }];
    expect(forward([])).toBeUndefined();
  });
});
