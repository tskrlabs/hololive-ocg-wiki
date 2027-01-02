/**
 * Show the Japanese original beside a translation (ADR 0009 D14, ADR 0017 D7).
 *
 * On by default since the redesign. Everyone who ever used the switch has "true" or "false"
 * stored, and that choice wins: only a browser that never touched it sees something new.
 */
import { usePreferences } from "~/composables/usePreferences";

export const useShowOriginal = () => {
  const { showOriginal } = usePreferences();
  return { enabled: showOriginal };
};
