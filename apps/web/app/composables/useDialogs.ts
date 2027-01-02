/**
 * Dialogs are history entries (ADR 0017 D5).
 *
 * Back used to leave the whole page when a dialog was open, because a dialog was nothing the
 * browser knew about; on a phone, Back is how you close things. Now opening one adds an entry
 * with the dialog's name in its state and the same URL. X, Esc, a press outside and Back all
 * end in the same place: one entry back, no dialog.
 *
 * The entry copies vue-router's own state, so the router sees a Back between two entries of one
 * page and does nothing.
 *
 * - A dialog opened from a dialog takes its place, so Back does not walk through menus.
 * - A dialog that leads to a page closes first, and the page is opened after that (`closeThen`),
 *   so Back from that page does not reopen the menu. ⚠️ Not by putting the page in the dialog's
 *   place: vue-router would give it the number of the entry before, and the two pages would
 *   share one scroll position.
 * - `leaving` holds a second close until the first has arrived. A double tap on X would go back
 *   twice otherwise, and the second one is the page.
 */

export type DialogName =
  | "filters"
  | "find"
  | "menu"
  | "language"
  | "display"
  | "amount"
  | "deck-menu"
  | "rename"
  | "import"
  | "share"
  | "picture"
  /** The small menu over a card in the hand. Not modal, and an entry like the others. */
  | "held";

export interface OpenDialog {
  name: DialogName;
  /** What it is about: a card, a deck, a picture. Plain data, because history keeps it. */
  arg?: string;
}

const isDialog = (value: unknown): value is OpenDialog =>
  typeof (value as OpenDialog | null)?.name === "string";

let leaving = false;
let leaveTimer: ReturnType<typeof setTimeout> | undefined;
/** Something asked for while a close was on its way. */
let queued: (() => void) | null = null;

const entryDialog = (): OpenDialog | null => {
  const found = (window.history.state as { dialog?: unknown } | null)?.dialog;
  return isDialog(found) ? found : null;
};

export const useDialogs = () => {
  const current = useState<OpenDialog | null>("dialog", () => null);

  const open = (name: DialogName, arg?: string) => {
    if (leaving) {
      queued = () => open(name, arg);
      return;
    }
    const dialog: OpenDialog = { name, ...(arg === undefined ? {} : { arg }) };
    const state = { ...window.history.state, dialog };
    if (entryDialog()) window.history.replaceState(state, "");
    else window.history.pushState(state, "");
    current.value = dialog;
  };

  const close = () => {
    if (!current.value) return;
    current.value = null;
    if (!entryDialog() || leaving) return;
    leaving = true;
    // `popstate` always follows, but a browser that swallows it must not lock the page.
    clearTimeout(leaveTimer);
    leaveTimer = setTimeout(() => arrived(), 500);
    window.history.back();
  };

  /**
   * Run something after the dialog is gone from the history.
   *
   * One task later: vue-router sees the same Back, and a navigation started before it has dealt
   * with that would be cancelled by it.
   */
  const closeThen = (then: () => void) => {
    if (!current.value && !leaving) return then();
    queued = () => setTimeout(then);
    close();
  };

  /** The browser has moved to an entry: show what it says. */
  const arrived = () => {
    clearTimeout(leaveTimer);
    leaving = false;
    current.value = entryDialog();
    const next = queued;
    queued = null;
    next?.();
  };

  return { current, open, close, closeThen, arrived };
};

/** For tests: nothing may leak from one to the next. */
export const resetDialogs = () => {
  clearTimeout(leaveTimer);
  leaving = false;
  queued = null;
};
