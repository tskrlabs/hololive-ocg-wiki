/**
 * The one short message at the bottom of the screen, with at most one thing to do about it.
 *
 * One at a time: a newer message replaces the last. Adding four cards quickly should not leave
 * four messages to read, and the Undo on screen always belongs to the last change.
 */
export interface Notice {
  text: string;
  action?: { label: string; run: () => void };
  /** Lies on the bottom bar and lets taps through. For "Copied", which covers nothing. */
  onBar?: boolean;
}

let timer: ReturnType<typeof setTimeout> | undefined;

export const useNotice = () => {
  const notice = useState<Notice | null>("notice", () => null);

  const hide = () => {
    clearTimeout(timer);
    notice.value = null;
  };

  const show = (text: string, options: Omit<Notice, "text"> = {}) => {
    clearTimeout(timer);
    notice.value = { text, ...options };
    timer = setTimeout(hide, options.action ? 9000 : 2600);
  };

  return { notice, show, hide };
};
