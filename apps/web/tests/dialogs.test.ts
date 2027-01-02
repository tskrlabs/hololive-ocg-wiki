/**
 * @vitest-environment happy-dom
 *
 * Dialogs and pages in the browser's history (ADR 0017 D5).
 *
 * The rule: everything that opens is one entry, and every way of closing it ends one entry back.
 * A mistake here walks a player in circles or out of the site.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { reset, route, router } from "./helpers/nuxt";
import { useDialogs } from "../app/composables/useDialogs";
import { usePageNav } from "../app/composables/usePageNav";

/** A history with real entries: happy-dom has no `back`. */
let entries: unknown[];
let at: number;
const goBack = () => {
  at--;
  useDialogs().arrived(); // What the `popstate` listener does.
};
beforeEach(() => {
  reset();
  entries = [{ position: 0 }];
  at = 0;
  vi.spyOn(window.history, "state", "get").mockImplementation(() => entries[at]);
  vi.spyOn(window.history, "pushState").mockImplementation((state) => {
    entries = [...entries.slice(0, at + 1), state];
    at++;
  });
  vi.spyOn(window.history, "replaceState").mockImplementation((state) => { entries[at] = state; });
  vi.spyOn(window.history, "back").mockImplementation(() => void setTimeout(goBack, 5));
});
afterEach(() => vi.restoreAllMocks());
const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

describe("a dialog", () => {
  it("is one entry, and closing it is one step back", async () => {
    const { open, close, current } = useDialogs();
    open("filters");
    expect(at).toBe(1);
    expect(entries[1]).toEqual({ position: 0, dialog: { name: "filters" } });
    close();
    expect(current.value).toBeNull();
    await settle();
    expect(at).toBe(0);
  });

  it("closes with Back", () => {
    useDialogs().open("menu");
    goBack();
    expect(useDialogs().current.value).toBeNull();
  });

  it("goes back once for a double tap on the cross", async () => {
    entries = [{}, {}];
    at = 1;
    const { open, close } = useDialogs();
    open("menu");
    close();
    close();
    await settle();
    expect(at).toBe(1);
  });

  it("opened from another takes its place", async () => {
    const { open, close, current } = useDialogs();
    open("menu");
    open("display");
    expect(at).toBe(1);
    expect(current.value?.name).toBe("display");
    close();
    await settle();
    expect(at).toBe(0);
  });

  it("opened while one is closing waits for it", async () => {
    const { open, close, current } = useDialogs();
    open("amount", "a");
    close();
    open("rename", "b");
    await settle();
    expect(current.value).toEqual({ name: "rename", arg: "b" });
    expect(at).toBe(1);
  });
});

describe("going to a page", () => {
  it("closes the dialog it came from first, so each page has an entry of its own", async () => {
    useDialogs().open("menu");
    router.push.mockImplementation(() => expect(at).toBe(0));
    usePageNav().go("/en/status");
    expect(useDialogs().current.value).toBeNull();
    await settle();
    expect(router.push).toHaveBeenCalledWith("/en/status");
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("is a step back when that is where you came from", () => {
    entries = [{ back: "/en/deck" }];
    usePageNav().go("/en/deck");
    expect(router.back).toHaveBeenCalledOnce();
    usePageNav().go("/en/decks");
    expect(router.push).toHaveBeenCalledWith("/en/decks");
  });

  it("does nothing when you are there", () => {
    route.fullPath = "/en/deck";
    usePageNav().go("/en/deck");
    expect(router.push).not.toHaveBeenCalled();
  });
});

describe("closing a page", () => {
  it("goes back, or to the card list when a link opened it", () => {
    entries = [{ back: "/en" }];
    usePageNav().closePage();
    expect(router.back).toHaveBeenCalledOnce();
    entries = [{ back: null }];
    usePageNav().closePage();
    expect(router.replace).toHaveBeenCalledWith("/en");
  });
});
