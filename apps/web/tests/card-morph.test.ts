/**
 * @vitest-environment happy-dom
 *
 * The card morph's decisions and its clean-up (ADR 0017 D2, D3).
 *
 * happy-dom has no view transitions and no layout, so what is pinned here is the part a
 * browser cannot show when it goes wrong: which navigations animate, that exactly one
 * element is ever named, that nothing is left behind, and that no step waits for a frame.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  findTile,
  MORPH_NAME,
  morphKind,
  morphMode,
  passTapsThrough,
  pressedDuringMorph,
  runMorph,
  visibleShare,
  waitFor,
} from "../app/composables/cardMorph";

const KEY = "hBP01/hBP01-006_SEC";

describe("which navigations are a card opening or closing", () => {
  const base = { fromKey: null, toKey: null, toOverlay: false, dialogShown: false };

  it("opens from the list to an overlay entry", () => {
    expect(morphKind({ ...base, toKey: KEY, toOverlay: true })).toBe("open");
  });

  it("leaves a card that opens as a page alone: there is no dialog to grow", () => {
    expect(morphKind({ ...base, toKey: KEY })).toBeNull();
  });

  it("closes only when the dialog is what was showing", () => {
    expect(morphKind({ ...base, fromKey: KEY, dialogShown: true })).toBe("close");
    expect(morphKind({ ...base, fromKey: KEY })).toBeNull();
  });

  it("ignores everything else", () => {
    expect(morphKind(base)).toBeNull();
    expect(
      morphKind({ fromKey: KEY, toKey: "hBP02/x", toOverlay: true, dialogShown: true }),
    ).toBeNull();
  });
});

describe("how it is shown", () => {
  const env = { uaTransition: false, reducedMotion: false, viewTransitions: true };

  it("prefers a view transition, and falls back to a flight", () => {
    expect(morphMode(env)).toBe("transition");
    expect(morphMode({ ...env, viewTransitions: false })).toBe("flight");
  });

  it("does not repeat a back swipe the browser already animated", () => {
    expect(morphMode({ ...env, uaTransition: true })).toBe("instant");
    expect(morphMode({ ...env, uaTransition: true, viewTransitions: false })).toBe("instant");
  });

  it("moves nothing under reduced motion", () => {
    expect(morphMode({ ...env, reducedMotion: true })).toBe("calm");
    expect(morphMode({ ...env, reducedMotion: true, viewTransitions: false })).toBe("instant");
  });
});

describe("visibleShare", () => {
  const frame = { left: 0, top: 0, right: 100, bottom: 100 };

  it.each([
    [1, { left: 10, top: 10, right: 20, bottom: 20 }],
    [0.5, { left: 0, top: -50, right: 100, bottom: 50 }],
    [0, { left: 0, top: 200, right: 100, bottom: 300 }],
    [0, { left: 5, top: 5, right: 5, bottom: 5 }],
  ])("is %f", (share, box) => {
    expect(visibleShare(box, frame)).toBe(share);
  });
});

/* -------------------------------------------------------------- with a DOM */

const rect = (top: number, height = 100) =>
  ({ left: 0, top, right: 70, bottom: top + height, width: 70, height }) as DOMRect;

function tile(top: number, hidden = false) {
  const link = document.createElement("a");
  link.setAttribute("href", `/en/card/${KEY}`);
  if (hidden) link.style.visibility = "hidden";
  link.innerHTML = `<div data-tile-art><img src="/x.webp"></div>`;
  link.getBoundingClientRect = () => rect(top);
  const art = link.firstElementChild as HTMLElement;
  art.getBoundingClientRect = () => rect(top);
  return { link, art };
}

function grid(...tiles: { link: HTMLElement }[]) {
  const scroller = document.createElement("div");
  scroller.className = "scroller";
  scroller.getBoundingClientRect = () => rect(0, 800);
  scroller.append(...tiles.map(({ link }) => link));
  document.body.append(scroller);
  return scroller;
}

function dialog() {
  const element = document.createElement("div");
  element.setAttribute("role", "dialog");
  element.innerHTML = `<div data-slot="scroll-area"><div data-card-hero="${KEY}"><img src="/x.webp"></div></div>`;
  element.firstElementChild!.getBoundingClientRect = () => rect(0, 800);
  const art = element.querySelector<HTMLElement>("[data-card-hero]")!;
  art.getBoundingClientRect = () => rect(20);
  document.body.append(element);
  return { element, art };
}

const named = () =>
  [...document.querySelectorAll<HTMLElement>("*")].filter(
    (element) => element.style.viewTransitionName === MORPH_NAME,
  );

describe("findTile", () => {
  afterEach(() => document.body.replaceChildren());

  it("skips the hidden nodes the scroller keeps for reuse", () => {
    const stale = tile(50, true);
    const live = tile(300);
    grid(stale, live);
    expect(findTile(KEY)).toBe(live.link);
  });

  it("is null when the tile is out of view or there is no grid", () => {
    expect(findTile(KEY)).toBeNull();
    grid(tile(-9999));
    expect(findTile(KEY)).toBeNull();
  });
});

describe("runMorph", () => {
  const listSettled = () => document.querySelector(".scroller") !== null;
  let frames: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    // ⚠️ The browser delivers no frames while a transition updates the page. A stub that
    // never calls back makes any step that waits for one hang, which is the point.
    frames = vi.fn(() => 0);
    vi.stubGlobal("requestAnimationFrame", frames);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    document.body.replaceChildren();
    Reflect.deleteProperty(document, "startViewTransition");
  });

  /** A view transition that records which elements carried the name on each side. */
  function fakeTransitions() {
    const seen: { before: HTMLElement[]; after: HTMLElement[] }[] = [];
    document.startViewTransition = ((update: () => Promise<void>) => {
      const before = named();
      const done = (async () => {
        await Promise.resolve();
        await update();
        seen.push({ before, after: named() });
      })();
      return { ready: done, finished: done, skipTransition: () => {} };
    }) as unknown as typeof document.startViewTransition;
    return seen;
  }

  it("names the tile, then the dialog's art, and clears both", async () => {
    const seen = fakeTransitions();
    const source = tile(300);
    grid(source);
    let target: HTMLElement | undefined;

    await runMorph({
      kind: "open",
      key: KEY,
      mode: "transition",
      navigate: () => {
        document.querySelector(".scroller")!.remove();
        target = dialog().art;
      },
      listSettled,
    });

    expect(seen).toEqual([{ before: [source.art], after: [target] }]);
    expect(named()).toEqual([]);
    expect(document.documentElement.dataset.cardMorph).toBeUndefined();
    expect(frames).not.toHaveBeenCalled();
  });

  it("closes back into the tile, once the grid says it is ready", async () => {
    const seen = fakeTransitions();
    const { element, art } = dialog();
    const target = tile(300);
    let settled = false;

    await runMorph({
      kind: "close",
      key: KEY,
      mode: "transition",
      navigate: () => {
        element.remove();
        grid(target);
        setTimeout(() => { settled = true; }, 30);
      },
      listSettled: () => settled,
    });

    expect(settled).toBe(true);
    expect(seen).toEqual([{ before: [art], after: [target.art] }]);
  });

  it("names nothing in the calm version", async () => {
    const seen = fakeTransitions();
    grid(tile(300));
    await runMorph({
      kind: "open",
      key: KEY,
      mode: "calm",
      navigate: () => void dialog(),
      listSettled,
    });
    expect(seen).toEqual([{ before: [], after: [] }]);
  });

  it("still navigates when the tile is off screen", async () => {
    const seen = fakeTransitions();
    grid(tile(-9999));
    const navigate = vi.fn(() => void dialog());
    await runMorph({ kind: "open", key: KEY, mode: "transition", navigate, listSettled });
    expect(navigate).toHaveBeenCalledOnce();
    expect(seen[0]!.before).toEqual([]);
  });

  it("marks the page during an instant swap, so the dialog's own zoom stays off", async () => {
    let during: string | undefined;
    await runMorph({
      kind: "open",
      key: KEY,
      mode: "instant",
      navigate: () => {
        during = document.documentElement.dataset.cardMorph;
        dialog();
      },
      listSettled,
    });
    expect(during).toBe("instant");
    expect(document.documentElement.dataset.cardMorph).toBeUndefined();
  });

  it("flies a copy without view transitions, and takes it away again", async () => {
    grid(tile(300));
    let copies = 0;
    Element.prototype.animate = vi.fn(function (this: Element) {
      copies = document.querySelectorAll(".card-flight").length;
      return { finished: Promise.resolve(), cancel: () => {} } as unknown as Animation;
    });
    let target: HTMLElement | undefined;
    await runMorph({
      kind: "open",
      key: KEY,
      mode: "flight",
      navigate: () => { target = dialog().art; },
      listSettled,
    });
    expect(copies).toBe(1);
    expect(document.querySelectorAll(".card-flight")).toHaveLength(0);
    expect(target!.style.visibility).toBe("");
  });
});

/** A view transition that changes the page at once and keeps moving until told to stop. */
function longTransition() {
  let finish = () => {};
  document.startViewTransition = ((update: () => Promise<void>) => {
    const ready = Promise.resolve().then(update);
    const finished = new Promise<void>((resolve) => { finish = resolve; });
    return { ready, finished, skipTransition: () => finish() };
  }) as unknown as typeof document.startViewTransition;
  return () => finish();
}

describe("presses while a card moves", () => {
  const html = document.documentElement;
  let stop = () => {};
  let finish = () => {};
  let running: Promise<void>;

  const press = (type: string, init: PointerEventInit = {}) =>
    html.dispatchEvent(
      new PointerEvent(type, { bubbles: true, isPrimary: true, button: 0, clientX: 5, clientY: 5, ...init }),
    );
  const browserClick = () =>
    html.dispatchEvent(
      new MouseEvent("click", { bubbles: true, cancelable: true, detail: 1, clientX: 5, clientY: 5 }),
    );

  /** Start closing into a tile, and count the clicks that reach it. */
  async function closing() {
    finish = longTransition();
    const { element } = dialog();
    const target = tile(300);
    const clicked = vi.fn((event: Event) => event.preventDefault());
    target.link.addEventListener("click", clicked);
    document.elementFromPoint = () => target.link;
    running = runMorph({
      kind: "close",
      key: KEY,
      mode: "transition",
      navigate: () => { element.remove(); grid(target); },
      listSettled: () => true,
    });
    await new Promise((resolve) => setTimeout(resolve, 20));
    return clicked;
  }

  beforeEach(() => { stop = passTapsThrough(); });
  afterEach(async () => {
    finish();
    await running;
    stop();
    document.body.replaceChildren();
    Reflect.deleteProperty(document, "startViewTransition");
    Reflect.deleteProperty(document, "elementFromPoint");
  });

  it("knows a press from during the move, even when asked after it", async () => {
    await closing();
    const during = { timeStamp: performance.now() };
    expect(pressedDuringMorph(during)).toBe(true);
    finish();
    await running;
    expect(pressedDuringMorph(during)).toBe(true);
    expect(pressedDuringMorph({ timeStamp: performance.now() + 1 })).toBe(false);
  });

  it("gives a tap to the tile under it once, with the browser's click (Chromium)", async () => {
    const clicked = await closing();
    press("pointerdown");
    press("pointerup");
    browserClick();
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(clicked).toHaveBeenCalledOnce();
  });

  it("gives it once without one too (WebKit), and swallows a late one", async () => {
    const clicked = await closing();
    press("pointerdown");
    press("pointerup");
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(clicked).toHaveBeenCalledOnce();
    browserClick();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(clicked).toHaveBeenCalledOnce();
  });

  it("does not take a scroll for a tap", async () => {
    const clicked = await closing();
    press("pointerdown");
    press("pointercancel");
    press("pointerdown");
    press("pointerup", { clientY: 90 });
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(clicked).not.toHaveBeenCalled();
  });

  it("gives the second half of a double tap to nobody while a card opens", async () => {
    finish = longTransition();
    const source = tile(300);
    grid(source);
    const clicked = vi.fn();
    source.link.addEventListener("click", clicked);
    document.elementFromPoint = () => source.link;
    running = runMorph({
      kind: "open", key: KEY, mode: "transition", navigate: () => void dialog(), listSettled: () => true,
    });
    await new Promise((resolve) => setTimeout(resolve, 20));
    press("pointerdown");
    press("pointerup");
    browserClick();
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(clicked).not.toHaveBeenCalled();
  });
});

describe("a cancelled run", () => {
  afterEach(() => {
    document.body.replaceChildren();
    Reflect.deleteProperty(document, "startViewTransition");
  });

  it("names nothing after it was cancelled", async () => {
    longTransition();
    grid(tile(300));
    const first = runMorph({
      kind: "open",
      key: KEY,
      mode: "transition",
      // The art arrives late, after the second run has taken over.
      navigate: () => void setTimeout(dialog, 40),
      listSettled: () => true,
    });
    await new Promise((resolve) => setTimeout(resolve, 10));
    const second = runMorph({
      kind: "open", key: "hBP02/none", mode: "instant", navigate: () => {}, listSettled: () => true,
    });
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(named()).toEqual([]);
    await Promise.all([first, second]);
  });
});

describe("waitFor", () => {
  it("gives up, so a missing page cannot hold the screen still", async () => {
    expect(await waitFor(() => false, 20)).toBe(false);
  });
});
