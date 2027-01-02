/**
 * The player's decks: what is stored, which one is open, and how to take a step back.
 *
 * ⚠️ **The stored shape is frozen** (ADR 0006 Q11, ADR 0014). `hololive-ocg-wiki-decks` holds
 * `Deck[]` exactly as it did before the redesign, and an older version of the site must be able
 * to read what this one writes: that is the way back from a bad release. Everything new has a
 * key of its own, which older versions ignore.
 *
 * | key | where | what |
 * |---|---|---|
 * | `hololive-ocg-wiki-decks` | localStorage | every deck, unchanged shape |
 * | `hololive-ocg-wiki-decks.pre-image-key` | localStorage | the original, kept once, before ADR 0014's migration |
 * | `hololive-ocg-wiki-current-deck` | localStorage | the id of the open deck, new in ADR 0017 |
 * | `hololive-ocg-wiki-undo` | sessionStorage | the last 20 states, gone with the tab |
 */

import { APP_VERSION } from "~/constants/app";
import { migrateDeck, migrateDecks } from "~/composables/cardRefs";
import * as deckCode from "~/composables/deckCode";
import {
  SECTIONS,
  sectionForCardType,
  type SectionSpec,
} from "~/composables/deckSections";
import { withCopies } from "~/composables/copyRules";
import type { CardTypeCode } from "@holo/schema/enums";
import type { Deck } from "~/types/deck";

export const STORAGE_KEY = "hololive-ocg-wiki-decks";
export const BACKUP_KEY = "hololive-ocg-wiki-decks.pre-image-key";
export const CURRENT_KEY = "hololive-ocg-wiki-current-deck";
export const UNDO_KEY = "hololive-ocg-wiki-undo";

const UNDO_STEPS = 20;

interface Snapshot {
  decks: Deck[];
  current: string | null;
}

/** Storage can be full, blocked or absent. None of those may break the page. */
function read(storage: () => Storage, key: string): string | null {
  try {
    return storage().getItem(key);
  } catch {
    return null;
  }
}

function write(storage: () => Storage, key: string, value: string | null): boolean {
  try {
    if (value === null) storage().removeItem(key);
    else storage().setItem(key, value);
    return true;
  } catch (error) {
    console.error(`Failed to save ${key}:`, error);
    return false;
  }
}

const local = () => window.localStorage;
const session = () => window.sessionStorage;

/** Do two decks hold the same cards under the same name? Order is not compared. */
export function sameDeck(a: Deck, b: Deck): boolean {
  const key = (ids: string[]) => JSON.stringify(Object.entries(deckCode.compressCardIds(ids)).sort());
  return (
    (a.name ?? "") === (b.name ?? "")
    && (a.author ?? "") === (b.author ?? "")
    && SECTIONS.every(({ field }) => key(a[field]) === key(b[field]))
  );
}

/** "Deck" to "Deck (2)", and "Deck (2)" to "Deck (3)", skipping names already taken. */
export function copyName(name: string, taken: readonly string[]): string {
  const base = name.replace(/ \(\d+\)$/, "");
  let n = 2;
  while (taken.includes(`${base} (${n})`)) n++;
  return `${base} (${n})`.trim();
}

export const useDecks = () => {
  const decks = useState<Deck[]>("decks", () => []);
  const currentId = useState<string | null>("currentDeckId", () => null);
  const undoStack = useState<Snapshot[]>("deckUndo", () => []);

  const currentDeck = computed<Deck | null>(
    () => decks.value.find((deck) => deck.id === currentId.value) ?? null,
  );

  /**
   * Read everything from storage. Called once when the app starts, and again when another tab
   * has written. Returns how many decks the ADR 0014 migration converted.
   *
   * ⚠️ The migration must run before anything reads a deck: a deck in the old id form names
   * different cards than it means to.
   */
  const load = (): number => {
    const savedCurrent = read(local, CURRENT_KEY);
    try {
      const snapshots = JSON.parse(read(session, UNDO_KEY) ?? "[]") as Snapshot[];
      undoStack.value = Array.isArray(snapshots) ? snapshots : [];
    } catch {
      undoStack.value = [];
    }

    const stored = read(local, STORAGE_KEY);
    let converted = 0;
    if (stored) {
      try {
        const loaded = JSON.parse(stored) as Deck[];
        if (!Array.isArray(loaded)) throw new Error("not a list");
        const result = migrateDecks(loaded);
        decks.value = result.decks;
        converted = result.convertedCount;
        if (converted > 0) {
          // Back up before the first write, and only once: a later load must not replace the
          // original with what this migration made of it.
          if (read(local, BACKUP_KEY) === null) write(local, BACKUP_KEY, stored);
          write(local, STORAGE_KEY, JSON.stringify(result.decks));
        }
      } catch (error) {
        // Unreadable. Leave it in storage untouched: it is the player's, and a later version
        // may make sense of it. Nothing is written until they change a deck.
        console.error("Failed to load decks from localStorage:", error);
      }
    } else {
      decks.value = [];
    }
    currentId.value = decks.value.some((d) => d.id === savedCurrent) ? savedCurrent : null;
    return converted;
  };

  const save = () => {
    write(local, STORAGE_KEY, JSON.stringify(decks.value));
    write(local, CURRENT_KEY, currentId.value);
    write(session, UNDO_KEY, JSON.stringify(undoStack.value));
  };

  /** Make a change that can be taken back. */
  const edit = (change: () => void) => {
    const before: Snapshot = {
      decks: JSON.parse(JSON.stringify(decks.value)) as Deck[],
      current: currentId.value,
    };
    undoStack.value = [...undoStack.value, before].slice(-UNDO_STEPS);
    change();
    save();
  };

  const undo = (): boolean => {
    const last = undoStack.value.at(-1);
    if (!last) return false;
    undoStack.value = undoStack.value.slice(0, -1);
    decks.value = last.decks;
    currentId.value = last.current;
    save();
    return true;
  };

  const createNewDeck = (name: string, author = ""): Deck => ({
    id: `${name}-${Date.now()}`,
    name,
    author,
    oshiCardIds: [],
    mainCardIds: [],
    yellCardIds: [],
    version: APP_VERSION,
    // Without this a fresh deck reads as legacy, and the next load would "migrate" its
    // image_keys into unresolved markers.
    cardRefFormat: "image-key",
  });

  const find = (deckId: string) => decks.value.find((deck) => deck.id === deckId) ?? null;

  /** Add a deck and open it. */
  const addDeck = (deck: Deck): Deck => {
    edit(() => {
      decks.value = [...decks.value, deck];
      currentId.value = deck.id;
    });
    return deck;
  };

  const updateDeck = (deckId: string, updates: Partial<Deck>) => {
    if (!find(deckId)) return;
    edit(() => {
      decks.value = decks.value.map((d) => (d.id === deckId ? { ...d, ...updates } : d));
    });
  };

  /** Open a deck, or none. Choosing is not a change, so there is nothing to undo. */
  const setCurrentDeck = (deckId: string | null) => {
    currentId.value = deckId;
    save();
  };

  const deleteDeck = (deckId: string) => {
    edit(() => {
      decks.value = decks.value.filter((deck) => deck.id !== deckId);
      if (currentId.value === deckId) currentId.value = null;
    });
  };

  const duplicateDeck = (deckId: string): Deck | null => {
    const original = find(deckId);
    if (!original) return null;
    const name = copyName(original.name ?? "", decks.value.map((d) => d.name ?? ""));
    const copy: Deck = { ...original, id: `${name}-${Date.now()}`, name };
    edit(() => {
      const at = decks.value.findIndex((d) => d.id === deckId);
      decks.value = decks.value.toSpliced(at + 1, 0, copy);
      currentId.value = copy.id;
    });
    return copy;
  };

  /** Take every card out of the open deck. Returns how many there were. */
  const clearDeck = (): number => {
    const deck = currentDeck.value;
    if (!deck) return 0;
    const count = SECTIONS.reduce((n, { field }) => n + deck[field].length, 0);
    if (count > 0) {
      updateDeck(deck.id, { oshiCardIds: [], mainCardIds: [], yellCardIds: [] });
    }
    return count;
  };

  /** Set the copies of one card in the open deck. Returns how many it holds now. */
  const setCopies = (cardRef: string, section: SectionSpec, want: number): number => {
    const deck = currentDeck.value;
    if (!deck) return 0;
    const { ids, copies } = withCopies(deck, section, cardRef, want);
    if (ids !== deck[section.field]) updateDeck(deck.id, { [section.field]: ids });
    return copies;
  };

  /**
   * Remove every copy of a reference, without knowing its card type (ADR 0014).
   *
   * An unresolved slot has no card and so no type, and this is the only way to get it out of a
   * deck. Searching all three sections is safe: a reference is only ever in one.
   */
  const removeRef = (cardRef: string): number => {
    const deck = currentDeck.value;
    if (!deck) return 0;
    let removed = 0;
    const updates: Partial<Deck> = {};
    for (const { field } of SECTIONS) {
      const ids = deck[field].filter((id) => id !== cardRef);
      removed += deck[field].length - ids.length;
      if (ids.length !== deck[field].length) updates[field] = ids;
    }
    if (removed > 0) updateDeck(deck.id, updates);
    return removed;
  };

  const getCardCount = (cardRef: string, cardTypeCode: CardTypeCode): number => {
    const section = sectionForCardType(cardTypeCode);
    if (!currentDeck.value || !section) return 0;
    return currentDeck.value[section.field].filter((id) => id === cardRef).length;
  };

  /**
   * Save a deck that came from a link.
   *
   * `replace` overwrites the saved deck with the same id. The old site always did that, without
   * a word, and a friend's older link could undo an evening's work. Now the player chooses.
   */
  const saveShared = (deck: Deck, how: "new" | "copy" | "replace"): Deck => {
    if (how === "replace" && find(deck.id)) {
      edit(() => {
        // Over the saved one, so a field this version does not know survives.
        decks.value = decks.value.map((d) => (d.id === deck.id ? { ...d, ...deck } : d));
        currentId.value = deck.id;
      });
      return deck;
    }
    if (how === "copy") {
      const name = copyName(deck.name ?? "", decks.value.map((d) => d.name ?? ""));
      return addDeck({ ...deck, id: `${name}-${Date.now()}`, name });
    }
    return addDeck(deck);
  };

  /** The backup file: the same list as storage, so there is one format to keep alive. */
  const exportDecks = (): string => JSON.stringify(decks.value, null, 1);

  /**
   * Bring decks back from a backup. Adds, and never replaces.
   *
   * A deck that is already here unchanged is skipped. One that is here but different comes back
   * as a copy, because either of the two may be the one worth keeping. Returns how many came
   * back, or `null` when the file is not a backup.
   */
  const restoreDecks = (text: string): number | null => {
    let incoming: Deck[];
    try {
      const parsed = JSON.parse(text) as unknown;
      if (!Array.isArray(parsed) || parsed.some((d) => typeof (d as Deck)?.id !== "string")) {
        return null;
      }
      incoming = (parsed as Deck[]).map((deck) =>
        migrateDeck({
          ...deck,
          oshiCardIds: deck.oshiCardIds ?? [],
          mainCardIds: deck.mainCardIds ?? [],
          yellCardIds: deck.yellCardIds ?? [],
        }).deck,
      );
    } catch {
      return null;
    }

    const added: Deck[] = [];
    for (const deck of incoming) {
      const have = [...decks.value, ...added].find((d) => d.id === deck.id);
      if (have && sameDeck(have, deck)) continue;
      if (!have) {
        added.push(deck);
        continue;
      }
      const name = copyName(deck.name ?? "", [...decks.value, ...added].map((d) => d.name ?? ""));
      added.push({ ...deck, id: `${name}-${Date.now()}-${added.length}`, name });
    }
    if (added.length > 0) edit(() => { decks.value = [...decks.value, ...added]; });
    return added.length;
  };

  /** The link to a deck. The code holds the whole deck, so it never expires. */
  const deckLink = (deck: Deck): { code: string; path: string; url: string } => {
    const code = deckCode.encode(deck);
    const path = useNuxtApp().$localePath({ name: "deck-code", params: { code } });
    return { code, path, url: `${window.location.origin}${path}` };
  };

  return {
    decks,
    currentId,
    currentDeck,
    canUndo: computed(() => undoStack.value.length > 0),

    load,
    undo,
    find,
    createNewDeck,
    addDeck,
    updateDeck,
    deleteDeck,
    duplicateDeck,
    clearDeck,
    setCurrentDeck,

    setCopies,
    removeRef,
    getCardCount,

    saveShared,
    exportDecks,
    restoreDecks,
    deckLink,
    sections: SECTIONS,
  };
};
