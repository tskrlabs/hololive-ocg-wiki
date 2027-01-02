/**
 * The card grid is one tab stop, and the arrow keys move within it (#60, #48 §6).
 *
 * With every tile its own tab stop, the page's last links were forty Tab presses away. So this
 * is the standard roving tabindex: one tile has `tabindex="0"`, the rest `-1`.
 *
 * The tile an arrow key aims at may not exist, because only the rows near the screen do. That is
 * why this keeps an index and not an element.
 */

/** How a key maps to a movement, given the live column count. */
export function targetIndex(
  key: string,
  current: number,
  columns: number,
  total: number,
): number | null {
  if (total <= 0) return null;
  const clamp = (value: number) => Math.max(0, Math.min(value, total - 1));

  switch (key) {
    case "ArrowRight":
      return clamp(current + 1);
    case "ArrowLeft":
      return clamp(current - 1);
    case "ArrowDown":
      // Clamped and not wrapped: jumping to the start of the list would be a surprise.
      return clamp(current + columns);
    case "ArrowUp":
      return clamp(current - columns);
    case "Home":
      return 0;
    case "End":
      return total - 1;
    case "PageDown":
      return clamp(current + columns * 4);
    case "PageUp":
      return clamp(current - columns * 4);
    default:
      return null;
  }
}

export const useGridRovingFocus = () => {
  /** The index with `tabindex="0"`. Survives the list, so Tab resumes after closing a card. */
  const activeIndex = useState<number>("gridRovingIndex", () => 0);

  const isTabbable = (index: number): boolean => index === activeIndex.value;

  /** A filter that shrinks the results must not leave the grid with no tab stop at all. */
  const clampTo = (total: number) => {
    activeIndex.value = Math.max(0, Math.min(activeIndex.value, total - 1));
  };

  return { activeIndex, isTabbable, clampTo };
};
