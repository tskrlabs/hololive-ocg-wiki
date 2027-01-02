/**
 * Tap a text to copy it (ADR 0017 D7).
 *
 * What you see is what you get: the translation copies the translation, the Japanese line copies
 * the Japanese.
 */
export const useCopyText = () => {
  const { t } = useI18n();
  const { show } = useNotice();

  /** `true` when it worked. Falls back to the old way on http, where a phone preview runs. */
  const write = async (text: string): Promise<boolean> => {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.cssText = "position:fixed;top:0;opacity:0";
      // Inside an open dialog, or its focus trap takes the selection back.
      (document.querySelector('[role="dialog"]') ?? document.body).append(area);
      const focused = document.activeElement as HTMLElement | null;
      area.select();
      let done = false;
      try {
        done = document.execCommand("copy");
      } catch {
        done = false;
      }
      area.remove();
      focused?.focus({ preventScroll: true });
      return done;
    }
  };

  const copy = async (text: string, message?: string): Promise<boolean> => {
    const done = await write(text);
    const short = text.replace(/\s+/g, " ");
    show(
      done
        ? (message ?? `${t("Copied")}: ${short.length > 60 ? `${short.slice(0, 59)}…` : short}`)
        : t("clipboard.failed"),
      { onBar: true },
    );
    return done;
  };

  return { copy };
};
