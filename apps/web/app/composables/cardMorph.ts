/**
 * A card grows out of its tile into the dialog, and shrinks back (ADR 0017 D2, D3).
 *
 * This hangs off the **router**, not off the click: the dialog's state is the URL (ADR 0009
 * D15), so a tile, the close button, Escape, back, forward and a back swipe all arrive here
 * as one navigation between a list and a card. `plugins/card-morph.client.ts` wires it.
 *
 * ⚠️ **Nothing that runs during the swap may wait for a frame.** While a view transition's
 * update callback is pending the browser stops rendering, so `requestAnimationFrame` and
 * `ResizeObserver` do not fire at all. Anything waiting on one sits there until the browser
 * gives up on the transition (about 4 s) and the page looks frozen. Use `nextTick` and timers.
 */

import { nextTick } from "vue";

export type MorphKind = "open" | "close";

/** How a navigation between the list and a card is shown. */
export type MorphMode =
  /** The card itself moves: a view transition with the card named. */
  | "transition"
  /** The card itself moves: a copy flown with one `transform` animation. */
  | "flight"
  /** Reduced motion: nothing travels, the two states cross-fade. */
  | "calm"
  /** No animation at all: the browser already played its own, or cannot cross-fade. */
  | "instant";

/** The name the moving card carries during a view transition. Styled in `card-effects.css`. */
export const MORPH_NAME = "card-hero";

/**
 * Is this navigation a card opening over the list, or closing back to it?
 *
 * `null` for everything else. A card URL opened as a *page* has no list behind it and no
 * dialog to grow, so it is not one of these.
 */
export function morphKind(navigation: {
  fromKey: string | null;
  toKey: string | null;
  /** The entry being entered is marked as an overlay. */
  toOverlay: boolean;
  /** The dialog for `fromKey` is on screen now. */
  dialogShown: boolean;
}): MorphKind | null {
  const { fromKey, toKey, toOverlay, dialogShown } = navigation;
  if (!fromKey && toKey && toOverlay) return "open";
  if (fromKey && !toKey && dialogShown) return "close";
  return null;
}

/**
 * Which treatment to use.
 *
 * `uaTransition` wins over everything: on a back swipe the browser has already slid the old
 * page away, and animating again plays the same move twice.
 */
export function morphMode(env: {
  uaTransition: boolean;
  reducedMotion: boolean;
  viewTransitions: boolean;
}): MorphMode {
  if (env.uaTransition) return "instant";
  if (env.reducedMotion) return env.viewTransitions ? "calm" : "instant";
  return env.viewTransitions ? "transition" : "flight";
}

interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

/** How much of `box` can be seen through `frame`, from 0 to 1. */
export function visibleShare(box: Box, frame: Box): number {
  const area = (box.right - box.left) * (box.bottom - box.top);
  if (area <= 0) return 0;
  const width = Math.min(box.right, frame.right) - Math.max(box.left, frame.left);
  const height = Math.min(box.bottom, frame.bottom) - Math.max(box.top, frame.top);
  return width <= 0 || height <= 0 ? 0 : (width * height) / area;
}

/**
 * Below this the card cross-fades instead of moving.
 *
 * A snapshot is not clipped by the scroll region its element sits in, so a card scrolled
 * almost out of the dialog would pop back into view at full size before it travelled.
 */
const ENOUGH_VISIBLE = 0.35;

/**
 * The tile showing a card in the grid, if it is on screen.
 *
 * ⚠️ Not just the first match for the URL: `RecycleScroller` keeps unused nodes in the
 * document, hidden and off-screen, still carrying the link of the card they last showed.
 */
export function findTile(key: string): HTMLElement | null {
  const scroller = document.querySelector(".scroller");
  if (!scroller) return null;
  const frame = scroller.getBoundingClientRect();
  const links = scroller.querySelectorAll<HTMLElement>(
    `a[href$="/card/${CSS.escape(key)}"]`,
  );
  for (const link of links) {
    if (getComputedStyle(link).visibility === "hidden") continue;
    if (visibleShare(link.getBoundingClientRect(), frame) > 0) return link;
  }
  return null;
}

/** The element that moves, on the list side. */
function tileArt(key: string): HTMLElement | null {
  const art = findTile(key)?.querySelector<HTMLElement>("[data-tile-art]") ?? null;
  const frame = art?.closest(".scroller")?.getBoundingClientRect();
  if (!art || !frame) return null;
  return visibleShare(art.getBoundingClientRect(), frame) >= ENOUGH_VISIBLE ? art : null;
}

/** The opened card's art inside the dialog, wherever it is scrolled to. */
export function dialogArt(key: string): HTMLElement | null {
  return document.querySelector<HTMLElement>(
    `[role="dialog"] [data-card-hero="${CSS.escape(key)}"]`,
  );
}

/** The element that moves, on the dialog side. */
function visibleDialogArt(key: string): HTMLElement | null {
  const art = dialogArt(key);
  const frame = art?.closest('[data-slot="scroll-area"]')?.getBoundingClientRect();
  if (!art || !frame) return art;
  return visibleShare(art.getBoundingClientRect(), frame) >= ENOUGH_VISIBLE ? art : null;
}

/** Poll without needing a frame (see the warning at the top). Resolves false on timeout. */
export async function waitFor(condition: () => boolean, timeout: number): Promise<boolean> {
  const deadline = performance.now() + timeout;
  for (let turn = 0; ; turn++) {
    if (condition()) return true;
    if (performance.now() > deadline) return false;
    // Most updates land within a few flushes; only then start giving up real time.
    if (turn < 6) await nextTick();
    else await new Promise((resolve) => setTimeout(resolve, 4));
  }
}

/**
 * The longest the screen may hold still while the other side is **built**.
 *
 * ⚠️ Never a wait for data. The plugin only starts a morph for a card that is already in
 * memory, so what this covers is the time a slow phone needs to mount the page.
 */
const SWAP_TIMEOUT = 700;

export interface MorphContext {
  kind: MorphKind;
  /** `image_key` of the card that moves. */
  key: string;
  mode: MorphMode;
  /** Let the router carry on. Called exactly once. */
  navigate: () => void;
  /** Is the grid mounted and back where it was? Answered by the list's own state. */
  listSettled: () => boolean;
}

/** Wait for the other side to be in the document, and return the element that lands there. */
async function arrival({ kind, key, listSettled }: MorphContext): Promise<HTMLElement | null> {
  if (kind === "open") {
    await waitFor(() => dialogArt(key) !== null, SWAP_TIMEOUT);
    const art = visibleDialogArt(key);
    // The tile just showed this image, so it is in memory, and waiting for the decode stops
    // the new snapshot from being taken of an empty frame. One that still has to download is
    // not waited for: the screen is frozen here.
    const image = art?.querySelector("img");
    if (image?.complete) {
      await Promise.race([
        image.decode().catch(() => {}),
        new Promise((resolve) => setTimeout(resolve, 120)),
      ]);
    }
    return art;
  }
  await waitFor(() => dialogArt(key) === null && listSettled(), SWAP_TIMEOUT);
  await nextTick();
  return tileArt(key);
}

interface Run {
  kind: MorphKind;
  /** Stop here: nothing moves any more and nothing stays named. */
  cancel: () => void;
  /** The page is in its new state, whether or not the card is still moving. */
  swapped: Promise<void>;
}

/** The run on screen. A new one clears up after it if it has not finished. */
let current: Run | null = null;

/** When the last run ended, on the clock `event.timeStamp` uses. */
let lastEnd = Number.NEGATIVE_INFINITY;

/**
 * Did this press start while a card was moving?
 *
 * ⚠️ While a view transition runs, the browser sends every press to `<html>`, wherever it
 * lands: the page is a picture then. To the dialog that is a press outside, so the second half
 * of a double tap closed the card the first half had opened.
 *
 * Asked about the press and not about now, because a touch is only reported to the dialog once
 * the finger is up, which can be after the card has come to rest.
 */
export function pressedDuringMorph(event: { timeStamp: number }): boolean {
  return current !== null || event.timeStamp <= lastEnd;
}

/** How far a finger may wander and still be tapping, and how long it may stay. */
const TAP_DISTANCE = 10;
const TAP_TIME = 700;

/** How long after a release a click still belongs to it. */
const CLICK_WAIT = 60;

/**
 * Give a tap on the list to what it was aimed at, when the card was still shrinking back.
 *
 * The list is on screen and looks ready from the first frame, but for 0.4 s the browser hands
 * its taps to `<html>`. So the tap ends the movement and is repeated on the live page. Only for
 * closing: a second tap while a card *opens* is half a double tap, and has nowhere to go.
 *
 * ⚠️ Chromium follows such a tap with a click on `<html>`. WebKit sends the press and the
 * release and then nothing, so there the tap has to be recognised from those two. A scroll is
 * not a tap: it ends in `pointercancel`, or too far away.
 *
 * @returns a function that stops listening
 */
export function passTapsThrough(): () => void {
  interface Tap {
    run: Run;
    x: number;
    y: number;
    time: number;
    timer?: ReturnType<typeof setTimeout>;
    repeated?: boolean;
  }
  let tap: Tap | null = null;

  const drop = () => {
    clearTimeout(tap?.timer);
    tap = null;
  };

  const repeat = async (on: Tap) => {
    clearTimeout(on.timer);
    on.repeated = true;
    await on.run.swapped;
    on.run.cancel();
    const target = document.elementFromPoint(on.x, on.y);
    if (!(target instanceof HTMLElement)) return;
    target
      .closest<HTMLElement>("a, button, input, select, textarea")
      ?.focus({ preventScroll: true });
    target.click();
  };

  const onPress = (event: PointerEvent) => {
    drop();
    if (current?.kind !== "close" || event.target !== document.documentElement) return;
    if (!event.isPrimary || event.button !== 0) return;
    tap = { run: current, x: event.clientX, y: event.clientY, time: event.timeStamp };
  };

  const onRelease = (event: PointerEvent) => {
    if (!tap || !event.isPrimary) return;
    const distance = Math.hypot(event.clientX - tap.x, event.clientY - tap.y);
    if (distance > TAP_DISTANCE || event.timeStamp - tap.time > TAP_TIME) return drop();
    const released = tap;
    released.timer = setTimeout(() => void repeat(released), CLICK_WAIT);
  };

  const onClick = (event: MouseEvent) => {
    // `detail` is 0 for `element.click()`, which is what `repeat` itself sends.
    if (!tap || event.detail === 0) return;
    const clicked = tap;
    drop();
    if (clicked.repeated) {
      // The browser's own click, arriving after the tap was already acted on.
      event.stopPropagation();
      event.preventDefault();
    } else if (event.target === document.documentElement) {
      event.stopPropagation();
      void repeat(clicked);
    }
    // Otherwise the card came to rest under the finger and the click found its own target.
  };

  const listeners = [
    ["pointerdown", onPress],
    ["pointerup", onRelease],
    ["pointercancel", drop],
    ["click", onClick],
  ] as [string, EventListener][];
  for (const [type, listener] of listeners) window.addEventListener(type, listener, true);
  return () => {
    drop();
    for (const [type, listener] of listeners) window.removeEventListener(type, listener, true);
  };
}

/**
 * Run one morph. Resolves when nothing is moving any more.
 *
 * `html[data-card-morph]` is set for the duration. CSS uses it to hold back the dialog's own
 * zoom, which would otherwise play underneath this one.
 */
export async function runMorph(context: MorphContext): Promise<void> {
  current?.cancel();

  const root = document.documentElement;
  const { kind, key, mode } = context;
  const source =
    mode === "transition" || mode === "flight"
      ? kind === "open" ? tileArt(key) : visibleDialogArt(key)
      : null;

  let cancelled = false;
  let swapped = () => {};
  const undo: (() => void)[] = [];
  const run: Run = {
    kind,
    cancel: () => {
      cancelled = true;
      undo.splice(0).forEach((step) => step());
    },
    swapped: new Promise((resolve) => {
      swapped = resolve;
    }),
  };
  current = run;
  root.dataset.cardMorph = mode;

  try {
    if (mode === "instant") {
      context.navigate();
      await arrival(context);
      swapped();
      // The dialog's entrance has to be over before the marker that silences it goes.
      if (kind === "open") await new Promise((resolve) => setTimeout(resolve, 250));
    } else if (mode === "flight") {
      await fly(context, source, undo, () => cancelled);
    } else {
      await transition(context, source, undo, () => cancelled, swapped);
    }
  } finally {
    swapped();
    if (current === run) {
      current = null;
      lastEnd = performance.now();
      run.cancel();
      delete root.dataset.cardMorph;
    }
  }
}

async function transition(
  context: MorphContext,
  source: HTMLElement | null,
  undo: (() => void)[],
  isCancelled: () => boolean,
  swapped: () => void,
) {
  const name = (element: HTMLElement) => {
    element.style.viewTransitionName = MORPH_NAME;
    const clear = () => {
      element.style.viewTransitionName = "";
    };
    undo.push(clear);
    return clear;
  };

  // Named now and not in the template: nodes are reused, and two elements with one name
  // abort the whole transition.
  const clearSource = source ? name(source) : undefined;

  const running = document.startViewTransition(async () => {
    clearSource?.();
    context.navigate();
    const target = await arrival(context);
    // Cancelled while the page was changing: the clean-up has already run, so a name given
    // now would stay behind and abort the next transition.
    if (target && context.mode === "transition" && !isCancelled()) name(target);
    swapped();
  });
  undo.push(() => running.skipTransition());

  // `ready` rejects when a transition is skipped, for example in a background tab. The page
  // is already correct then; only the animation is missing.
  running.ready.catch(() => {});
  await running.finished.catch(() => {});
}

/**
 * The same move without view transitions: a copy of the art flies between the two places.
 *
 * A copy, because the real art sits inside a scroll region that would clip it on the way.
 */
async function fly(
  context: MorphContext,
  source: HTMLElement | null,
  undo: (() => void)[],
  isCancelled: () => boolean,
) {
  const image = source?.querySelector("img");
  const from = source?.getBoundingClientRect();
  if (!image || !from?.width) {
    context.navigate();
    await arrival(context);
    return;
  }

  const copy = image.cloneNode() as HTMLImageElement;
  copy.className = "card-flight";
  copy.alt = "";
  copy.setAttribute("aria-hidden", "true");
  Object.assign(copy.style, {
    left: `${from.left}px`,
    top: `${from.top}px`,
    width: `${from.width}px`,
    height: `${from.height}px`,
  });
  document.body.append(copy);
  undo.push(() => copy.remove());

  context.navigate();
  const target = await arrival(context);
  const to = target?.getBoundingClientRect();
  if (isCancelled()) return;
  if (!target || !to?.width) {
    await copy.animate([{ opacity: 1 }, { opacity: 0 }], 160).finished.catch(() => {});
    return;
  }

  target.style.visibility = "hidden";
  undo.push(() => target.style.removeProperty("visibility"));
  const move = `translate(${to.left - from.left}px, ${to.top - from.top}px) scale(${to.width / from.width})`;
  const flight = copy.animate([{ transform: "none" }, { transform: move }], {
    duration: 380,
    easing: "cubic-bezier(0.2, 0.8, 0.2, 1)",
    fill: "forwards",
  });
  undo.push(() => flight.cancel());
  await flight.finished.catch(() => {});
}
