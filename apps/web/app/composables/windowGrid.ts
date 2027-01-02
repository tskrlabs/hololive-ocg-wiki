/**
 * Which tiles to draw, for a grid that scrolls with the page (ADR 0017 D3).
 *
 * With all 3,337 tiles in the page it scrolled at 12 frames a second on a slow phone, so only
 * the rows near the screen exist. This is plain arithmetic over one row height.
 *
 * It replaced `RecycleScroller`. That one scrolls a box of its own, and the page scrolls now.
 * It also reuses nodes, and every hard problem here came from that: focus lost when it sorted
 * them 300 ms after mounting, links of other cards left on hidden nodes, and a restore that had
 * to wait for frames the browser does not give during a view transition.
 */
import type { GridGeometry } from "~/composables/gridColumns";

/** Rows drawn beyond the screen, above and below. */
export const OVERSCAN = 2;

export interface RowRange {
  first: number;
  /** Exclusive. */
  last: number;
}

/** The rows to draw when the grid's top edge is `top` px from the top of the screen. */
export function visibleRows(
  top: number,
  screen: number,
  rowHeight: number,
  rows: number,
): RowRange {
  if (rowHeight <= 0 || rows <= 0) return { first: 0, last: 0 };
  const clamp = (n: number) => Math.max(0, Math.min(rows, n));
  const first = clamp(Math.floor(-top / rowHeight) - OVERSCAN);
  const last = clamp(Math.ceil((screen - top) / rowHeight) + OVERSCAN);
  return { first, last: Math.max(first, last) };
}

/**
 * The indexes to draw, in order.
 *
 * `held` is drawn even when it is far off screen: the tile with keyboard focus. Were it to
 * leave the page, focus would fall back to the start of the document.
 */
export function visibleIndexes(
  range: RowRange,
  columns: number,
  count: number,
  held: number | null = null,
): number[] {
  const start = range.first * columns;
  const end = Math.min(count, range.last * columns);
  const indexes = Array.from({ length: Math.max(0, end - start) }, (_, i) => start + i);
  if (held === null || held < 0 || held >= count || (held >= start && held < end)) return indexes;
  return held < start ? [held, ...indexes] : [...indexes, held];
}

/**
 * How far to scroll so that a change of shape leaves the same card in the same place.
 *
 * Opening a deck makes room for the card controls, and turning a phone changes the columns. The
 * row at the top of the screen then holds other cards, or sits elsewhere.
 */
export function keepPlace(
  top: number,
  before: Pick<GridGeometry, "columns" | "itemSize">,
  after: Pick<GridGeometry, "columns" | "itemSize">,
): number {
  if (top >= 0 || before.itemSize <= 0) return 0;
  const offset = -top;
  const row = Math.floor(offset / before.itemSize);
  const into = (offset - row * before.itemSize) / before.itemSize;
  const newRow = Math.floor((row * before.columns) / after.columns);
  return (newRow + into) * after.itemSize - offset;
}
