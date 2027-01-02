/**
 * @vitest-environment happy-dom
 *
 * The player's decks in storage (ADR 0006 Q11, ADR 0014, ADR 0017 D6).
 *
 * The format is frozen in both directions: this version reads what every older one wrote, and an
 * older one must be able to read what this one writes, because that is the way back from a bad
 * release.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

import { reset } from "./helpers/nuxt";
import {
  BACKUP_KEY,
  copyName,
  CURRENT_KEY,
  sameDeck,
  STORAGE_KEY,
  UNDO_KEY,
  useDecks,
} from "../app/composables/decks-states";
import { SECTIONS } from "../app/composables/deckSections";
import { decode } from "../app/composables/deckCode";
import type { Deck } from "../app/types/deck";

const A = "hBP01/hBP01-010_C";
const main = SECTIONS.find((s) => s.key === "main")!;

/** As `hololive-ocg-wiki-decks` looks on the site before the redesign. */
const saved = (over: Partial<Deck> = {}): Deck => ({
  id: "大会 ~ デッキ-1764000000000",
  name: "大会 ~ デッキ",
  author: "そら",
  oshiCardIds: ["hBP01/hBP01-001_OSR"],
  mainCardIds: [A, A, "hBP01/hBP01-011_U", A],
  yellCardIds: Array<string>(20).fill("hY01/hY01-001_C"),
  version: "0.9.0",
  cardRefFormat: "image-key",
  ...over,
});
const put = (decks: unknown) => localStorage.setItem(STORAGE_KEY, JSON.stringify(decks));
const stored = () => JSON.parse(localStorage.getItem(STORAGE_KEY)!) as Deck[];

beforeEach(() => {
  reset();
  vi.useRealTimers();
});

describe("decks saved by the site before the redesign", () => {
  it("are read as they are, and stay that way in storage", () => {
    const text = JSON.stringify([saved(), saved({ id: "b", author: undefined })]);
    localStorage.setItem(STORAGE_KEY, text);
    const decks = useDecks();
    expect(decks.load()).toBe(0);
    expect(decks.decks.value).toEqual(JSON.parse(text));
    decks.setCurrentDeck("b"); // The first write.
    expect(localStorage.getItem(STORAGE_KEY)).toBe(text);
    expect(localStorage.getItem(BACKUP_KEY)).toBeNull();
  });

  it("are converted from the old ids once, with the original kept", () => {
    const old = [saved({ mainCardIds: ["999999"], cardRefFormat: undefined })];
    put(old);
    const original = localStorage.getItem(STORAGE_KEY);
    expect(useDecks().load()).toBe(1);
    expect(stored()[0]!.cardRefFormat).toBe("image-key");
    expect(stored()[0]!.mainCardIds).toEqual(["unresolved:999999"]);
    expect(localStorage.getItem(BACKUP_KEY)).toBe(original);
    expect(useDecks().load()).toBe(0);
    expect(localStorage.getItem(BACKUP_KEY)).toBe(original);
  });

  it("are left alone when they cannot be read", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    localStorage.setItem(STORAGE_KEY, "{broken");
    useDecks().load();
    expect(localStorage.getItem(STORAGE_KEY)).toBe("{broken");
    error.mockRestore();
  });
});

describe("what this version writes", () => {
  it("has only the fields the old one knows", () => {
    const decks = useDecks();
    decks.load();
    decks.addDeck(decks.createNewDeck("New", "me"));
    decks.setCopies(A, main, 3);
    expect(Object.keys(stored()[0]!).sort()).toEqual(
      ["author", "cardRefFormat", "id", "mainCardIds", "name", "oshiCardIds", "version", "yellCardIds"],
    );
    expect(stored()[0]!.mainCardIds).toEqual([A, A, A]);
  });

  it("keeps a field it does not know", () => {
    put([{ ...saved(), later: "kept" }]);
    const decks = useDecks();
    decks.load();
    decks.setCurrentDeck(saved().id);
    decks.setCopies(A, main, 1);
    expect(stored()[0]).toMatchObject({ later: "kept" });
  });

  it("goes only into keys of its own beside the old one", () => {
    const decks = useDecks();
    decks.load();
    decks.addDeck(decks.createNewDeck("New"));
    expect(Object.keys({ ...localStorage }).sort()).toEqual([CURRENT_KEY, STORAGE_KEY].sort());
    expect(Object.keys({ ...sessionStorage })).toEqual([UNDO_KEY]);
  });

  it("does not break the page when storage is full", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    const decks = useDecks();
    expect(() => decks.addDeck(decks.createNewDeck("New"))).not.toThrow();
    expect(decks.currentDeck.value?.name).toBe("New");
    full.mockRestore();
    error.mockRestore();
  });
});

describe("the open deck", () => {
  it("is open again after a reload, unless it is gone", () => {
    put([saved()]);
    localStorage.setItem(CURRENT_KEY, saved().id);
    useDecks().load();
    expect(useDecks().currentDeck.value?.name).toBe("大会 ~ デッキ");
    localStorage.setItem(CURRENT_KEY, "gone");
    useDecks().load();
    expect(useDecks().currentDeck.value).toBeNull();
  });
});

describe("undo", () => {
  it("brings back a deleted deck exactly, and which one was open", () => {
    put([saved(), saved({ id: "b" })]);
    const decks = useDecks();
    decks.load();
    decks.setCurrentDeck(saved().id);
    const before = localStorage.getItem(STORAGE_KEY);
    decks.deleteDeck(saved().id);
    expect(decks.currentDeck.value).toBeNull();
    expect(decks.undo()).toBe(true);
    expect(localStorage.getItem(STORAGE_KEY)).toBe(before);
    expect(decks.currentDeck.value?.id).toBe(saved().id);
  });

  it("survives a reload, goes back twenty steps, and then says so", () => {
    put([saved({ mainCardIds: [] })]);
    const decks = useDecks();
    decks.load();
    decks.setCurrentDeck(saved().id);
    for (let n = 1; n <= 25; n++) decks.setCopies(A, main, n);
    decks.load();
    let steps = 0;
    while (decks.undo()) steps++;
    expect(steps).toBe(20);
    expect(stored()[0]!.mainCardIds).toHaveLength(5);
  });

  it("has nothing to undo when nothing changed", () => {
    put([saved()]);
    const decks = useDecks();
    decks.load();
    decks.setCurrentDeck(saved().id);
    decks.setCopies(A, main, 3);
    expect(decks.canUndo.value).toBe(false);
  });
});

describe("a deck from a link", () => {
  const mine = saved();
  const theirs = saved({ mainCardIds: [A] });
  beforeEach(() => {
    put([mine]);
    useDecks().load();
  });

  it("is saved as a copy and leaves the saved one alone", () => {
    const copy = useDecks().saveShared(theirs, "copy");
    expect(stored()).toHaveLength(2);
    expect(stored()[0]).toEqual(mine);
    expect(copy.id).not.toBe(mine.id);
    expect(copy.name).toBe("大会 ~ デッキ (2)");
  });

  it("replaces only when asked to, and that can be undone", () => {
    useDecks().saveShared(theirs, "replace");
    expect(stored()).toEqual([theirs]);
    useDecks().undo();
    expect(stored()).toEqual([mine]);
  });

  it("is the same deck whatever the order of its cards", () => {
    expect(sameDeck(mine, { ...mine, mainCardIds: [...mine.mainCardIds].reverse() })).toBe(true);
    expect(sameDeck(mine, theirs)).toBe(false);
  });

  it("has a link that reads back as the same deck", () => {
    const { url, code } = useDecks().deckLink(mine);
    expect(url).toContain("/en/deck/");
    expect(sameDeck(decode(code)!, mine)).toBe(true);
    expect(decode(code)!.id).toBe(mine.id);
  });
});

describe("the backup", () => {
  it("brings back what is missing, skips what is the same, and never overwrites", () => {
    put([saved(), saved({ id: "b", name: "B" })]);
    const decks = useDecks();
    decks.load();
    const file = decks.exportDecks();
    decks.deleteDeck("b");
    decks.updateDeck(saved().id, { mainCardIds: [] });
    expect(decks.restoreDecks(file)).toBe(2);
    expect(stored().map((d) => d.name)).toEqual(["大会 ~ デッキ", "大会 ~ デッキ (2)", "B"]);
    expect(stored()[0]!.mainCardIds).toEqual([]);
    expect(decks.restoreDecks(JSON.stringify(stored()))).toBe(0);
  });

  it("reads a file with the old ids", () => {
    const decks = useDecks();
    decks.load();
    decks.restoreDecks(JSON.stringify([saved({ cardRefFormat: undefined, mainCardIds: ["999999"] })]));
    expect(stored()[0]!.mainCardIds).toEqual(["unresolved:999999"]);
  });

  it.each(["", "{}", "[1]", '[{"name":"x"}]', "<html>"])("refuses %j and changes nothing", (text) => {
    put([saved()]);
    const decks = useDecks();
    decks.load();
    expect(decks.restoreDecks(text)).toBeNull();
    expect(stored()).toEqual([saved()]);
  });
});

it("numbers copies without repeating a name", () => {
  expect(copyName("A", [])).toBe("A (2)");
  expect(copyName("A (2)", ["A", "A (2)"])).toBe("A (3)");
  expect(copyName("", [])).toBe("(2)");
});
