/**
 * @vitest-environment happy-dom
 *
 * Closing a card gives focus back to its tile, and keeps it there (#48 §6, ADR 0017).
 *
 * `RecycleScroller` moves its nodes about 300 ms after the list mounts, and a moved node
 * loses focus. Firefox and WebKit fire no event for that, so a single `focus()` call looked
 * right and left the reader on `<body>`.
 */
import { computed, ref } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const KEY = "hBP01/hBP01-006_SEC";
const states = new Map<string, unknown>();
const useState = (key: string, init: () => unknown) => {
  if (!states.has(key)) states.set(key, ref(init()));
  return states.get(key);
};
Object.assign(globalThis, {
  computed,
  useState,
  useRoute: () => ({ path: "/en", fullPath: "/en" }),
  useRouter: () => ({}),
  useLocalePath: () => (path: string) => path,
});
const { useCardMorphState } = await import("../app/composables/useCardMorphState");
Object.assign(globalThis, { useCardMorphState });
const { useCardRoute } = await import("../app/composables/useCardRoute");

let frame: FrameRequestCallback | null = null;
/** Run the next frame at a given time. False once nothing is asking for one. */
const tick = (time: number) => {
  const run = frame;
  frame = null;
  run?.(time);
  return run !== null;
};

const box = { left: 0, top: 0, right: 100, bottom: 100, width: 100, height: 100 } as DOMRect;

describe("focus returns to the tile", () => {
  let tile: HTMLAnchorElement;

  beforeEach(() => {
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      frame = callback;
      return 1;
    });
    document.body.innerHTML = `<div class="scroller"><a href="/en/card/${KEY}">card</a></div><button>other</button>`;
    tile = document.querySelector("a")!;
    for (const element of [tile, tile.parentElement!]) element.getBoundingClientRect = () => box;
    useCardMorphState().lastOpenedKey.value = KEY;
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    frame = null;
  });

  it("takes it again when the scroller drops it", () => {
    useCardRoute().restoreTileFocus();
    tick(0);
    expect(document.activeElement).toBe(tile);

    tile.blur();
    tick(300);
    expect(document.activeElement).toBe(tile);

    tick(1000);
    expect(tick(1016)).toBe(false);
  });

  it("lets go as soon as the reader focuses something else", () => {
    useCardRoute().restoreTileFocus();
    tick(0);
    const other = document.querySelector("button")!;
    other.focus();
    tick(16);
    expect(document.activeElement).toBe(other);
    expect(tick(32)).toBe(false);
  });

  it("stops when the tile has been scrolled away", () => {
    useCardRoute().restoreTileFocus();
    tick(0);
    tile.remove();
    tick(16);
    expect(tick(32)).toBe(false);
  });
});
