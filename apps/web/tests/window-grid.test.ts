/** Which tiles exist while the page scrolls (ADR 0017 D3). */
import { describe, expect, it } from "vitest";

import { gridGeometry } from "../app/composables/gridColumns";
import { keepPlace, OVERSCAN, visibleIndexes, visibleRows } from "../app/composables/windowGrid";

describe("visibleRows", () => {
  it("covers the screen at every scroll position", () => {
    const [row, rows, screen] = [300, 400, 844];
    for (let scrolled = -900; scrolled < row * rows + 900; scrolled += 37) {
      const { first, last } = visibleRows(-scrolled, screen, row, rows);
      const firstSeen = Math.max(0, Math.floor(scrolled / row));
      const lastSeen = Math.min(rows, Math.ceil((scrolled + screen) / row));
      if (lastSeen > firstSeen) {
        expect(first).toBeLessThanOrEqual(firstSeen);
        expect(last).toBeGreaterThanOrEqual(lastSeen);
      }
      expect(last - first).toBeLessThanOrEqual(Math.ceil(screen / row) + 1 + OVERSCAN * 2);
    }
  });

  it("is empty for an empty list or a grid that has no size yet", () => {
    expect(visibleRows(0, 844, 300, 0)).toEqual({ first: 0, last: 0 });
    expect(visibleRows(0, 844, 0, 10)).toEqual({ first: 0, last: 0 });
  });
});

describe("visibleIndexes", () => {
  it("ends with the list, in an unfinished row", () => {
    expect(visibleIndexes({ first: 1, last: 3 }, 3, 8)).toEqual([3, 4, 5, 6, 7]);
  });

  it("keeps the tile with the focus, on the side it is on", () => {
    expect(visibleIndexes({ first: 2, last: 3 }, 2, 20, 0)).toEqual([0, 4, 5]);
    expect(visibleIndexes({ first: 2, last: 3 }, 2, 20, 19)).toEqual([4, 5, 19]);
    expect(visibleIndexes({ first: 2, last: 3 }, 2, 20, 4)).toEqual([4, 5]);
  });

  it("forgets it when the list has become shorter", () => {
    expect(visibleIndexes({ first: 0, last: 1 }, 2, 4, 19)).toEqual([0, 1]);
  });
});

describe("keepPlace", () => {
  it("does nothing while the list has not reached the top of the screen", () => {
    expect(keepPlace(200, { columns: 2, itemSize: 300 }, { columns: 4, itemSize: 200 })).toBe(0);
  });

  it("keeps the same row at the top when a deck is opened", () => {
    const before = gridGeometry(390);
    const after = gridGeometry(390, { building: true });
    const scrolled = before.itemSize * 50 + 40;
    const row = (scrolled + keepPlace(-scrolled, before, after)) / after.itemSize;
    expect(Math.floor(row)).toBe(50);
  });

  it("keeps the same card at the top when the columns change", () => {
    const before = { columns: 2, itemSize: 320 };
    const after = { columns: 4, itemSize: 280 };
    const scrolled = 320 * 30; // Card 60 is the first one on screen.
    expect((scrolled + keepPlace(-scrolled, before, after)) / after.itemSize).toBe(15);
  });
});
