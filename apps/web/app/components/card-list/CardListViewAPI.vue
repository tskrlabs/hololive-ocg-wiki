<script setup lang="ts">
import { vResizeObserver } from "@vueuse/components";
import { useDebounceFn } from "@vueuse/core";
import { RotateCcw, TriangleAlert } from "lucide-vue-next";
import { RecycleScroller } from "vue-virtual-scroller";
import "vue-virtual-scroller/dist/vue-virtual-scroller.css";

// A pure function rather than an auto-import: it is the arrow-key arithmetic, and
// `tests/roving-focus.test.ts` exercises it over every geometry without a DOM.
import { targetIndex } from "~/composables/useGridRovingFocus";

const { locale, t } = useI18n();
const filter = useFilter();
const cardQuery = useCardQuery();

/**
 * Keyboard focus survives `RecycleScroller` reusing DOM nodes (#48 §6).
 *
 * Verified in Chromium before the fix: focus a tile, scroll 6000px, and focus is gone to
 * `<body>` — so the next Tab restarts from the top of the document. The scroller has no
 * concept of the focused node; it only knows which items are in view.
 */
useScrollerFocus();

/**
 * Where the grid was before a card was opened (#59).
 *
 * The list unmounts when a card URL is pushed (D15), so this survives outside it. See the
 * composable for why the offset is restored rather than the component kept alive.
 */
const scrollMemory = useGridScrollMemory();

/**
 * The grid is one tab stop, and the arrows move within it (#60, #48 §6).
 *
 * Measured before this: the grid was ~40 tab stops, so tabbing past it to the footer was
 * not realistically possible. The list owns the movement because moving focus needs the
 * live column count *and* the scroller — a target tile may not be mounted at all, so it
 * has to be scrolled into existence before it can be focused.
 *
 * The composable is called up here with the other state because `scrollToTop` reads it;
 * the handlers that need `displayedCards` and `gridColCount` are defined further down,
 * after those exist.
 */
const roving = useGridRovingFocus();

// Ref to the virtual scroller
const virtualScroller = ref();

// Scroll position tracking
const scrollPosition = ref(0);
const shouldPreserveScroll = ref(false);

// Pagination state
const pageSize = ref(200); // Increased for virtual scrolling

/**
 * How many pages are on screen — seeded from the query, not from 1 (#59, third time).
 *
 * ⚠️ **This is component-local state describing something that outlives the component.**
 * Opening a card unmounts the list (D15), so a plain `ref(1)` comes back saying "one page"
 * over a `cards` array that `useState` faithfully preserved at three. Everything downstream
 * then works correctly from a false premise.
 *
 * `cardQuery.page` is the same number kept where the cards are kept, written by both
 * `getFilteredCards` and `loadMore`. Reading it here is what makes the two agree across a
 * remount; it is a `ref` rather than a computed because `loadMore` advances it locally
 * before the query confirms.
 */
const currentPage = ref(cardQuery.page.value);
const hasMore = computed(() => {
  return cardQuery.cards.value.length < cardQuery.total.value;
});

/**
 * Virtual scroller geometry.
 *
 * The rule lives in `gridColumns.ts` — columns follow from a target tile width rather
 * than from a breakpoint ladder, which is what stops the cards shrinking as the window
 * grows (#43). `RecycleScroller` cannot measure its own children, so both axes are
 * computed here and passed as props.
 *
 * ⚠️ **The geometry now depends on two pieces of *state*, not only on width** (#37 §5).
 * Compact mode drops the text block and gains a column on a phone; show-original adds a
 * line to every tile. Both change `itemSize`, which is how the scroller positions rows —
 * so a stale value does not degrade gracefully, it overlaps the whole grid.
 */
const { density } = useCardDensity();
const { enabled: showOriginal } = useShowOriginal();

const geometryOptions = computed(() => ({
  showsText: showsText(density.value),
  showsOriginal: showOriginal.value,
  compactMobileBonus: true,
}));

/**
 * The last width the observer reported, kept so state changes can re-measure.
 *
 * `useState`, so the list that mounts when a card closes starts from the width it really had
 * rather than from 1280. The first guess is then right, and the scroller is not built twice
 * while the card waits to shrink into it (ADR 0017 D3).
 */
const observedWidth = useState<number>("gridWidth", () => 1280);

/**
 * The whole geometry, in **one** value — including whether it has been measured (#74).
 *
 * ⚠️ **This shape is a correctness property, not a tidiness preference.** The scroll
 * restore (#59) may only run once the geometry is real, and "real" has to mean *all* of it:
 *
 * - `columns` decides where a given card sits, and is in the scroller's `:key`, so a wrong
 *   value means a remount is still coming that will discard whatever was restored.
 * - `itemSize` is the row height a pixel offset is implicitly denominated in, and it
 *   changes at nearly **every** width — including widths where the column count does not.
 *   Measured in Chromium: at 1512px and at 1600px the grid is 6 columns before and after
 *   the observer reports, while `itemSize` moves 334.36 → 319.64 and 334.36 → 339.88.
 *
 * Held separately, those two facts had to be *remembered* to be kept in step: three refs
 * assigned one after another, guarded by a fourth flag, with nothing but convention saying
 * the four belonged together. #59 has now been fixed twice, the second time because the
 * first fix's assumption was true of the data and false of the geometry — so here the
 * invariant is made structural. There is one assignment, so a half-measured grid is not a
 * state this component can be in.
 *
 * The initial value is a guess: `gridGeometry(1280)` computed before the grid has been laid
 * out, carrying `measured: false` to say so. A `ResizeObserver` replaces it wholesale a
 * frame or two after mount.
 */
const grid = shallowRef({
  ...gridGeometry(observedWidth.value, geometryOptions.value),
  /** False until a `ResizeObserver` has reported a real width. See `scheduleScrollRestore`. */
  measured: false,
});

/**
 * The only writer of `grid`, which is what makes the invariant above hold.
 *
 * ⚠️ Assign the object, never a field of it. `grid.value.columns = …` would reintroduce
 * exactly the drift this shape exists to prevent, and `shallowRef` would not even notify on
 * it. `measured` is part of the same write for the same reason: a geometry and the claim
 * that it has been measured are one fact.
 */
function measure(width: number, measured: boolean) {
  grid.value = { ...gridGeometry(width, geometryOptions.value), measured };
}

/**
 * Read-only views, so the ~20 call sites below (and the template) stay as they were.
 *
 * Computeds rather than destructuring: they track `grid`, and they cannot be assigned to,
 * which is the point — the single-writer rule is enforced by the types rather than by a
 * comment asking future readers to be careful.
 */
const gridColCount = computed(() => grid.value.columns);
const itemSize = computed(() => grid.value.itemSize);
const itemSecondarySize = computed(() => grid.value.itemSecondarySize);
const hasMeasured = computed(() => grid.value.measured);

/**
 * Measure without waiting for the observer.
 *
 * ⚠️ Needed because a card closes inside a view transition, and the browser delivers no
 * `ResizeObserver` callbacks and no frames until the page has finished changing. Waiting for
 * one there is a deadlock: the restore waits for a width, and the width waits for the restore.
 *
 * Arrives at the observer's own number, `contentRect.width`: the box without its border,
 * padding and scrollbar.
 */
function measureNow() {
  const element = virtualScroller.value?.$el as HTMLElement | undefined;
  if (!element?.getBoundingClientRect) return;

  const style = getComputedStyle(element);
  const px = (value: string) => Number.parseFloat(value) || 0;
  const scrollbar =
    element.offsetWidth
    - element.clientWidth
    - px(style.borderLeftWidth)
    - px(style.borderRightWidth);
  const width =
    element.getBoundingClientRect().width
    - px(style.borderLeftWidth)
    - px(style.borderRightWidth)
    - px(style.paddingLeft)
    - px(style.paddingRight)
    - scrollbar;
  if (width <= 0) return;

  observedWidth.value = width;
  measure(width, true);
}

function onResizeObserver(entries: ResizeObserverEntry[]) {
  const [entry] = entries;
  if (!entry) return;

  const { width } = entry.contentRect;
  if (!width || width <= 0) return;

  observedWidth.value = width;
  // The observer has reported, so this geometry is measured rather than assumed — the one
  // thing a pending scroll restore is waiting for.
  measure(width, true);
}

/**
 * Re-measure when the mode changes, not only when the width does.
 *
 * Without this the observer is the only path to `itemSize`, and flipping a toggle resizes
 * nothing — so the grid would keep the previous mode's row height until the next window
 * resize. `tests/grid.test.ts` pins the heights themselves; this is the wiring that
 * delivers them, which is the half a pure test cannot see (F-019).
 *
 * `measured` is carried through rather than set: whether the *width* came from an observer
 * is unchanged by the density toggle. Asserting `true` here would let a toggle flipped
 * before the first observer callback unblock a scroll restore against the 1280px guess;
 * forcing `false` would stall a restore that is legitimately ready.
 */
watch(geometryOptions, () => measure(observedWidth.value, grid.value.measured));

// Debounced filter application - simplified
const applyFilters = useDebounceFn(async () => {
  // Reset pagination first
  currentPage.value = 1;

  // Make the API call directly - the cardStore will handle loading states
  await cardQuery.getFilteredCards(
    filter.filter.value,
    locale.value,
    1,
    pageSize.value
  );
}, 300); // Slightly increased debounce for API calls

/**
 * Fetch the first page **only if the list is not already showing results** (#59, third time).
 *
 * ⚠️ This exists because `getFilteredCards` *replaces* the list with a single page, and on
 * the return-from-a-card path that is a truncation rather than a load.
 *
 * The sequence, which is a race the restore appeared to win:
 *
 * 1. Infinite scroll appends pages 2 and 3 — `cards` holds 600.
 * 2. Tapping a card unmounts the list; `cards` survives in `useState`, still 600.
 * 3. `onMounted` starts *both* `applyFilters()` (debounced 300ms) and
 *    `scheduleScrollRestore()` (a rAF loop that settles in two or three frames).
 * 4. The restore wins, sees 600, matches the `itemCount` guard, writes the offset and
 *    consumes the memory. **It succeeds** — which is why nothing looked wrong here.
 * 5. ~300ms later the debounced fetch lands. Page 1 is in `pageCache`, so it resolves with
 *    no request and no loading state, and assigns `cards.value` back to 200.
 * 6. The scroller's content collapses from 100 rows to 34, and the browser silently
 *    re-clamps the offset that had just been restored correctly.
 *
 * The landing spot is what identifies it: a *failed* restore leaves you at 0, but a clamp
 * leaves you at the ceiling of the truncated list. So every scroll deeper than one page
 * lands on the same card near the end of page 1, no matter how far down you were — and
 * shallow scrolls, which are under that ceiling, survive untouched.
 *
 * Refetching pages 1..N instead would also avoid the truncation, at N D1 round trips on
 * every card close — against a read budget `loadMore` already skips its COUNT query to
 * protect (F-014). Nothing is stale: `cards`, `total` and `page` are one `useState` unit,
 * and a filter or locale change routes through `applyFilters` rather than here.
 *
 * The condition is on the *state* rather than on `cards.length`, because the states this
 * must skip and the states it must not are not distinguishable by a count:
 *
 * - `ready` is the case this exists for — results are on screen, keep them.
 * - `loading` / `refiltering` already have a request in flight; a second would race it.
 * - `error` **must** still fetch. It is reached with an empty list, and skipping would
 *   leave a failed list stranded with no automatic retry across a remount (#45).
 * - `empty` still fetches too. A genuine zero-result is cheap to re-ask — page 1 of that
 *   filter is in `pageCache`, so it costs no request — and it keeps this from being a
 *   second place that decides what an empty list means.
 */
const applyFiltersIfNeeded = () => {
  const { status } = cardQuery.state.value;
  if (status === "ready" || status === "loading" || status === "refiltering") return;
  applyFilters();
};

// Load more cards for infinite scroll with virtual scroller
const loadMore = async () => {
  if (cardQuery.isLoading.value || !hasMore.value) return;

  // Save current scroll position before loading
  if (virtualScroller.value && virtualScroller.value.$el) {
    scrollPosition.value = virtualScroller.value.$el.scrollTop;
    shouldPreserveScroll.value = true;
  }

  currentPage.value++;
  await cardQuery.loadMore(
    filter.filter.value,
    locale.value,
    currentPage.value,
    pageSize.value
  );
};

// Virtual scroller infinite loading with improved scroll handling
const handleScrollEnd = useDebounceFn(() => {
  // Load more when reaching the end of virtual scroller
  if (hasMore.value && !cardQuery.isLoading.value) {
    loadMore();
  }
}, 100); // Debounce to prevent multiple rapid calls

/**
 * Return to the top of the list.
 *
 * A new filter replaces the items but not the scroll offset, so without this the first
 * page of a fresh result set renders under a viewport still scrolled to where the last
 * one was — the user applies a filter and appears to land in the middle of it. Invisible
 * until infinite scroll started working, because there was never a second page to be
 * scrolled into.
 *
 * `shouldPreserveScroll` is cleared alongside: it belongs to the append path, and a
 * pending restore would otherwise scroll us straight back down.
 */
const scrollToTop = () => {
  shouldPreserveScroll.value = false;
  scrollPosition.value = 0;
  // The roving tabindex goes back to the first card with the scroll (#60). Left where it
  // was, it could point past the end of a smaller result set — and then *no* tile would
  // be tabbable, silently dropping the grid out of the tab order.
  roving.activeIndex.value = 0;
  // A remembered offset belongs to the *previous* result set (#59). The count guard in
  // `restore` would usually catch that, but two different filters can match the same
  // number of cards — so the offset is dropped where the intent is known rather than
  // left for a heuristic.
  scrollMemory.forget();
  virtualScroller.value?.scrollToItem?.(0);
};

/**
 * A fresh result set starts at the top; an appended page does not (#38 §4).
 *
 * This replaces a watcher-on-`isLoading` that created a second watcher per filter change,
 * tore it down inside a `nextTick`, and carried a 5-second safety timeout in case it
 * never fired. All of that machinery existed to drive the full-screen overlay, which is
 * gone (D17) — but `scrollToTop` was *inside* it and fixes a real bug, so it moves here.
 *
 * The transition is what matters, not the flag: entering `ready` from `loading` or
 * `refiltering` means new results are in the DOM. An append never passes through either,
 * so scroll position survives it by construction rather than by a flag someone must
 * remember to clear.
 */
watch(
  () => cardQuery.state.value.status,
  (status, previous) => {
    if (status !== "ready" || (previous !== "loading" && previous !== "refiltering")) return;

    // ⚠️ Returning from a card is a `loading → ready` pass that must **not** reset the
    // scroll (#59).
    //
    // Opening a card unmounts this component (D15), so coming back re-runs `onMounted`'s
    // `applyFilters()` — and even though that resolves from `useState` with no request, it
    // still moves the query through `loading` to `ready`. This watcher then read that as
    // "new results are in the DOM" and scrolled to the top, undoing the restore that had
    // already happened. Traced in Chromium: the offset was written correctly and then
    // overwritten a tick later.
    //
    // A pending memory is the signal that this transition is a *return*, not a new result
    // set. `onMounted` consumes it, so this only sees one while the restore is in flight.
    if (scrollMemory.isPending()) return;

    scrollToTop();
  },
);

// Apply filters when filter changes - simplified
watch(
  () => filter.filter.value,
  () => {
    // Reset pagination when filters change
    currentPage.value = 1;
    applyFilters();
  },
  {
    deep: true,
    immediate: false, // Prevent immediate execution on mount
  }
);

// Also update when locale changes
watch(
  () => locale.value,
  () => {
    // Reset pagination when locale changes
    currentPage.value = 1;
    cardQuery.clearCache();
    applyFilters();
  }
);

/**
 * Put the scroll back, retrying until it sticks (#59, and D18's reflow).
 *
 * A single deferred attempt is not enough and neither is a frame or two. The scroller
 * only exists once `shouldRenderScroller` is true, which waits on a width from a
 * `ResizeObserver`; and even then it renders one viewport of rows before it knows its
 * full height, so a position set too early is clamped to 0 and lost. Measured in
 * Chromium, the whole sequence settles within ~200ms of the list remounting.
 *
 * ⚠️ There are **two** ways to be too early, and only one of them announces itself. A
 * scroller with no rows yet *fails* the restore, which is recoverable — that is the retry
 * below. A scroller with the wrong *column count* **succeeds** and is then thrown away by
 * the remount that corrects it; see `hasMeasured` inside.
 *
 * **Giving up must `forget()`**: a memory left behind keeps `isPending()` true, which
 * would suppress the scroll-to-top on every later filter change.
 *
 * Shared by both remount paths, because both need exactly this. Returning from a card
 * remounts *this component* and is driven from `onMounted`; opening the deck panel
 * remounts only the **scroller** — via its `:key`, which carries the column count — so
 * `onMounted` never runs and the panel watcher drives it instead. The element and the
 * component instance are both passed: an offset is restored by writing `scrollTop`, an
 * index by the scroller's own `scrollToItem`.
 *
 * ⚠️ **Retries are flushes and then timers, never frames.** A card closes inside a view
 * transition, where no frame comes until the list is back in place (ADR 0017 D3).
 */
const scheduleScrollRestore = () => {
  let attempts = 0;
  let flushes = 0;
  const later = (retry: () => void) => {
    if (flushes++ < 4) nextTick(retry);
    else setTimeout(retry, 16);
  };
  const tryRestore = () => {
    if (!scrollMemory.isPending()) return;

    // ⚠️ **Wait for the measured geometry, not merely for a scroller** — the regression
    // that reopened #59.
    //
    // The geometry starts as `gridGeometry(1280)`, a guess, and the observer corrects it
    // shortly after mount. Restoring against the guess *works* — the write lands, reads
    // back, and consumes the memory — and is then destroyed by the remount the correction
    // causes, because the column count is in the scroller's `:key`. The position is lost,
    // and it looks exactly like never having tried.
    //
    // Traced in Chromium at five widths. The bug appears only where the guess is wrong,
    // which is why it survived review — at 1512px and 1600px the grid really is 6 columns
    // and the restore holds:
    //
    // | viewport | measured columns | 6 → ? | outcome |
    // |---|---|---|---|
    // | 1280 | 5 | changed | lost |
    // | 1512 | 6 | same    | kept |
    // | 1600 | 6 | same    | kept |
    // | 1728 | 7 | changed | lost |
    // | 1920 | 8 | changed | lost |
    //
    // ⚠️ The column count is **not** a proxy for "the geometry has settled" (#74). At the
    // two widths above where the columns hold, `itemSize` still moves — 334.36 → 319.64 at
    // 1512px — and a pixel offset is denominated in row heights. `measured` covers the
    // whole geometry precisely because it is written as part of it; see `grid` above.
    //
    // This is D18's "restore waits for the reflow, not the toggle" — the same trap, on the
    // path that does not toggle anything. Retrying (rather than giving up) is what makes it
    // safe: the observer fires within a frame or two, well inside the attempt budget.
    if (!hasMeasured.value) {
      if (++attempts > 20) {
        scrollMemory.forget();
        return;
      }
      later(tryRestore);
      return;
    }

    if (
      scrollMemory.restore(
        virtualScroller.value?.$el as HTMLElement | undefined,
        displayedCards.value.length,
        virtualScroller.value,
      )
    ) {
      // The scroller normally hears about a new offset from a scroll event, which is also
      // delivered with a frame. Tell it directly, so the tiles exist now.
      virtualScroller.value?.updateVisibleItems?.(false);
      return;
    }
    if (++attempts > 20) {
      scrollMemory.forget();
      return;
    }
    later(tryRestore);
  };
  nextTick(tryRestore);
};

/**
 * Opening or closing the deck panel reflows the grid; the card being looked at must not
 * move (D18, amended).
 *
 * The panel takes 384px, so `<main>` shrinks and the column count drops — 6 → 4 at
 * 1512px. `gridColCount` is in the scroller's `:key`, so the scroller **remounts** and
 * lands back at offset 0. The same loss as #59, from a different cause: there the whole
 * page navigated, here only the grid's shape changed.
 *
 * It cannot reuse #59's pixel offset. The reflow changes how far down the list a given
 * card sits while leaving `itemCount` — the guard — untouched, so a pixel restore would
 * pass every check and still land ~20 cards away. What survives a reflow is *which card*,
 * so this remembers an index.
 *
 * ⚠️ `flush: "pre"` is load-bearing: the default runs after the DOM has updated, by which
 * point the reflow has happened and `scrollTop`/`itemSize` describe the *new* layout —
 * the very numbers this exists to capture before they change.
 */
const deckPanel = useDeckPanel();

watch(
  () => deckPanel.isOpen.value && deckPanel.isPushed.value,
  () => {
    scrollMemory.rememberIndex(
      virtualScroller.value?.$el as HTMLElement | undefined,
      itemSize.value,
      gridColCount.value,
      displayedCards.value.length,
    );
  },
  { flush: "pre" },
);

/**
 * Restore when the geometry actually changes — **not** when the panel toggles.
 *
 * ⚠️ These are two different moments, and restoring at the wrong one loses the position
 * in a way that looks exactly like not having tried. The reflow is driven by a
 * `ResizeObserver`, which fires asynchronously *after* `<main>` has been narrowed, so at
 * the toggle the scroller still has its old column count and its old rows. A restore
 * scheduled there finds a perfectly working scroller, succeeds against the **old**
 * geometry, and consumes the memory — and then the observer arrives, the column count
 * changes, the `:key` changes, and the scroller remounts at offset 0 with nothing left to
 * put it back.
 *
 * So the capture is keyed on the panel (before the reflow, while the old numbers are
 * still true) and the restore on `gridColCount` (after it, once the remount is certain).
 *
 * This watcher is the same signal the scroller's `:key` is built from, so it cannot
 * disagree about whether a remount happened. It runs on any column change, including a
 * window resize — harmless, because `isPending()` is false unless something asked for a
 * restore.
 */
watch(gridColCount, () => {
  if (scrollMemory.isPending()) scheduleScrollRestore();
});

/**
 * On mount: apply the filters, and put the scroll back if we are returning from a card.
 *
 * Both happen here because both are "the list just appeared". `applyFilters` is debounced
 * and resolves from `useState` when nothing changed, so returning from a card costs no
 * request — measured: closing a card dialog makes **zero** API calls.
 *
 * The restore waits for the scroller to actually exist and have its rows. `nextTick`
 * alone is not enough: `shouldRenderScroller` gates on a measured width, which arrives
 * from a `ResizeObserver` a frame later, so at `nextTick` the element is often still the
 * fallback grid.
 *
 * ⚠️ `applyFiltersIfNeeded` rather than `applyFilters`: returning from a card must not
 * refetch page 1 *over* a list that infinite scroll had grown to several pages. See that
 * function for the full trace — the truncation lands after the restore has already
 * succeeded, so it reads as the restore having failed.
 */
onMounted(() => {
  applyFiltersIfNeeded();
  // Only on the way back from a card. A first visit has nothing to restore, and the observer
  // reports soon enough.
  if (scrollMemory.isPending()) measureNow();
  scheduleScrollRestore();
});

/**
 * What to render (D17, #38).
 *
 * One question, asked once, instead of `isLoading && !cards.length` assembled at four
 * call sites in an order each had to get right.
 */
const state = cardQuery.state;

// Use the filtered cards from the store
const displayedCards = computed(() => cardQuery.cards.value);

const onGridMove = (key: string, from: number) => {
  const next = targetIndex(key, from, gridColCount.value, displayedCards.value.length);
  if (next === null || next === from) return;
  roving.focusIndex(next, virtualScroller.value);
};

/**
 * Never let the tabbable index point past the end of the list.
 *
 * `scrollToTop` covers the filter path, but the result set can also shrink without one —
 * a retry landing on fewer cards, or a locale switch. If the index outran the list, no
 * tile would carry `tabindex="0"` and the grid would drop out of the tab order entirely,
 * which is a worse bug than the one this feature fixes.
 */
watch(() => displayedCards.value.length, roving.clampTo);


/** Ask again. The failed page was never cached, so this is a real retry. */
const retry = () => {
  applyFilters();
};

/** Clear the filters for real, rather than telling the user to (#38 §2). */
const resetFilters = () => {
  filter.clear(undefined, true);
};

/**
 * Roughly one screen of skeletons — enough to fill the viewport, not the whole list.
 *
 * Keyed off the live column count so the placeholder grid matches the real one at every
 * width; a fixed count would be a short row on a wide display and a long scroll on a
 * phone.
 */
const skeletonCount = computed(() => gridColCount.value * 4);

/**
 * What a screen reader is told about the list, once per state change.
 *
 * The skeletons are `aria-hidden` precisely so this can be the single announcement —
 * twenty "loading placeholder"s is noise, and the outcome is the information. D4 leaves
 * the states no colour to signal with, which makes the spoken channel load-bearing rather
 * than a courtesy.
 */
const liveMessage = computed(() => {
  const current = state.value;
  switch (current.status) {
    case "loading":
      return t("Loading cards");
    case "refiltering":
      return t("Applying filters");
    case "ready":
      return t("{total} cards", { total: current.total });
    case "empty":
      return t("No cards found");
    case "error":
      return t(`errors.cards.${current.kind}.title`);
    default:
      return "";
  }
});

// Computed property to check if virtual scroller should be rendered
const shouldRenderScroller = computed(() => {
  return (
    displayedCards.value.length > 0 &&
    itemSize.value > 0 &&
    itemSecondarySize.value > 0 &&
    gridColCount.value > 0
  );
});

// Watch for changes in displayed cards to preserve scroll position
watch(
  () => displayedCards.value.length,
  async (newLength, oldLength) => {
    // Only preserve scroll when cards are added (not when filtering)
    if (newLength > oldLength && shouldPreserveScroll.value) {
      await nextTick();
      if (virtualScroller.value && virtualScroller.value.$el) {
        virtualScroller.value.$el.scrollTop = scrollPosition.value;
        shouldPreserveScroll.value = false;
      }
    }
  }
);
</script>

<template>
  <!--
    A flex column filling the region the shell gives it (#44). The scroller needs a real
    height to inherit; before the shell change there was none to inherit, which is how it
    came to be `height: 100dvh` — a whole viewport, sitting between a sticky header and a
    sticky footer, with ~138px of the list hidden underneath them.
  -->
  <div class="flex h-full flex-col">
    <!--
      A 2px indeterminate bar, and **nothing else** while refiltering (D17, #38 §2).

      What was here was `fixed inset-0 bg-background/80 backdrop-blur-sm` — a full-screen
      blur thrown over the exact results being refined, at the one moment the user most
      wants to see them. With the rail (#36) it would also have covered the filters doing
      the refining.

      `--foreground` at low opacity, not a hue: D4 leaves the palette none, and progress
      is not one of the things `--destructive` is for.
    -->
    <div v-if="state.status === 'refiltering'" class="h-0.5 shrink-0 overflow-hidden">
      <div class="h-full w-1/3 animate-[loading-bar_1.2s_ease-in-out_infinite] bg-foreground/40"></div>
    </div>

    <!--
      One live region for the whole list, so a screen reader hears the outcome once.

      The skeletons are `aria-hidden` precisely because this exists: twenty announcements
      of "loading placeholder" is noise, and the state change is the information.
    -->
    <p class="sr-only" role="status" aria-live="polite">{{ liveMessage }}</p>

    <!--
      First load: skeletons at the real geometry (#38 §2).

      A spinner said "something is happening"; skeletons say *what* is coming and reserve
      the space for it, so the arrival does not reflow the page.
    -->
    <div
      v-if="state.status === 'loading'"
      class="grid min-h-0 grow content-start gap-3 overflow-hidden p-2"
      :style="{ gridTemplateColumns: `repeat(${gridColCount}, minmax(0, 1fr))` }"
    >
      <CardTileSkeleton v-for="n in skeletonCount" :key="n" />
    </div>

    <!-- Virtual Scroller for cards grid -->
    <div
      v-else-if="displayedCards.length > 0"
      class="flex min-h-0 grow flex-col"
    >
      <!--
        Refiltering **dims** the previous results rather than covering them (D17).

        `opacity-60` plus `pointer-events-none`: they stay readable, so a user can see
        what is being narrowed and can tell the new set from the old one when it lands,
        but cannot click a card that is about to be replaced.
      -->
      <div
        class="min-h-0 grow transition-opacity"
        :class="state.status === 'refiltering' ? 'pointer-events-none opacity-60' : ''"
      >
        <!--
          The scroller's key carries **every input to the geometry**, not just the column
          count. `RecycleScroller` caches each item's position from the `itemSize` it was
          constructed with, so a changed row height has to remount it — otherwise rows
          keep the old spacing and overlap. Density and the show-original toggle both
          change that height (#37 §5), and both were missing from this key.
        -->
        <RecycleScroller
          v-if="shouldRenderScroller"
          ref="virtualScroller"
          :key="`scroller-${gridColCount}-${locale}-${density}-${showOriginal}`"
          class="scroller p-2"
          :items="displayedCards"
          :item-size="itemSize"
          :item-secondary-size="itemSecondarySize"
          :grid-items="gridColCount"
          :buffer="600"
          key-field="id"
          :emit-update="true"
          @scroll-end="handleScrollEnd"
          v-resize-observer="onResizeObserver"
        >
          <!--
            No `aspect-400/559` on the tile any more: the tile is art *plus* text now, and
            forcing the card's ratio onto the whole thing would crop the name it exists to
            show. The ratio lives on the art element inside `CardItem`, where it belongs.
          -->
          <!--
            `index` comes from the scroller's own slot, so it is the item's position in
            the result set rather than in the mounted window — which is what the roving
            tabindex has to key on (#60).
          -->
          <template #default="{ item, index }">
            <div class="p-1">
              <CardItem :item="item" :index="index" @move="onGridMove" />
            </div>
          </template>
        </RecycleScroller>

        <!--
          Fallback grid, rendered until the resize observer reports a width.

          This carried its own copy of the breakpoint ladder
          (`xl:grid-cols-8 2xl:grid-cols-10`), so it had the same bug: a *smaller* card at
          1536px than at 1440px. Fixing only the scroller would have left it live here.

          `auto-fill` keys on the minimum track rather than on a target, so it is not
          identical to `columnsForWidth` — it fills to whatever fits above `MIN_TILE`
          instead of aiming at `TARGET_TILE`. What it does share is the property the bug
          was about: columns are derived from width, so the tile can never fall below
          150px and adding a column can never shrink the grid's floor. #43.
        -->
        <div
          v-else
          class="grid h-full grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-2 overflow-y-auto p-2"
        >
          <div v-for="item in displayedCards" :key="item.id">
            <CardItem :item="item" />
          </div>
        </div>
      </div>

      <!--
        Loading the next page appends skeletons **below** the results (#38 §2), leaving
        everything already on screen untouched. This is the one loading treatment that
        must not dim anything: the user is reading the rows above it.
      -->
      <div
        v-if="cardQuery.isAppending.value"
        class="grid shrink-0 gap-3 px-2 pb-2"
        :style="{ gridTemplateColumns: `repeat(${gridColCount}, minmax(0, 1fr))` }"
      >
        <CardTileSkeleton v-for="n in gridColCount" :key="`more-${n}`" />
      </div>
    </div>

    <!--
      The fetch failed (#45).

      This has to come *before* the empty state, because both are reached with an empty
      card list and only one of them is about the user's filters. Telling someone whose
      API is unreachable to "try adjusting your filters" sends them to a control that
      cannot possibly help, and reads as "this wiki has no cards".

      No colour and no red icon: `--destructive` is reserved for destructive *actions*,
      not for reporting that a fetch failed (D4, #38 §6). Weight and an icon carry it.
    -->
    <div
      v-else-if="state.status === 'error'"
      class="flex grow justify-center items-center min-h-[200px]"
    >
      <div class="text-center">
        <TriangleAlert class="mx-auto mb-2 size-6" aria-hidden="true" />
        <p class="text-lg font-medium">
          {{ $t(`errors.cards.${state.kind}.title`) }}
        </p>
        <p class="text-sm text-muted-foreground mt-1">
          {{ $t(`errors.cards.${state.kind}.detail`) }}
        </p>
        <Button variant="outline" size="sm" class="mt-4" @click="retry">
          {{ $t("errors.retry") }}
        </Button>
      </div>
    </div>

    <!--
      A genuine zero-result — the only state where the filters really are the answer, and
      the only one that should say so.

      The button *clears* them rather than advising the user to (#38 §2). "Try adjusting
      your filters" beside no control is advice; a Reset button is the adjustment.
    -->
    <div
      v-else-if="state.status === 'empty'"
      class="flex grow justify-center items-center min-h-[200px]"
    >
      <div class="text-center">
        <p class="text-lg font-medium">{{ $t("No cards found") }}</p>
        <p class="text-sm text-muted-foreground mt-1">
          {{ $t("Try adjusting your filters") }}
        </p>
        <Button variant="outline" size="sm" class="mt-4" @click="resetFilters">
          <RotateCcw aria-hidden="true" /> {{ $t("Reset") }}
        </Button>
      </div>
    </div>

    <!--
      Results summary — back in normal flow (#44), and below `lg` only (#36 §4).

      It was `fixed`, and its comment recorded why: *"In flow it sits below a scroller
      that is `height: 100dvh`, so it is never on screen — which is how it came to be
      commented out, and why 'Showing 200 of 2448' went unseen while infinite scroll was
      broken."* That was this bug, diagnosed and worked around rather than fixed. With
      the scroller sized to the space it actually has, below the scroller *is* on screen,
      so the workaround and its `bottom-13 md:bottom-16` guess both go.

      Above `lg` the rail carries the count instead: it is query feedback, and the rail is
      where the query lives. Two live counts on one screen would be one too many, and the
      rail's is the one beside the controls that change it.
    -->
    <div
      v-if="displayedCards.length > 0"
      class="shrink-0 border-t px-2 py-1 text-right text-xs text-muted-foreground lg:hidden"
    >
      {{
        $t("Showing {count} of {total} cards", {
          count: displayedCards.length,
          total: cardQuery.total.value,
        })
      }}
    </div>
  </div>
</template>

<style lang="css" scoped>
/*
 * The scroller fills its parent rather than the viewport (#44).
 *
 * It used to be `height: 100dvh` between a sticky header and a sticky footer, each 69px,
 * so ~138px of the list was permanently hidden underneath the chrome — 17% of the list
 * at an 800px viewport. The commented-out `50vh`/`60vh`/`70vh` ladder below it was an
 * earlier attempt at the same problem by guessing; both are gone now that the shell is a
 * flex column and there is a real height to inherit.
 */
.scroller {
  height: 100%;
}

/*
 * The refiltering bar's sweep (#38 §2).
 *
 * Indeterminate on purpose: the request's duration is unknown, and a bar that pretends to
 * know is worse than one that admits it. It replaces a full-screen backdrop blur, so the
 * results it reports on stay visible throughout.
 *
 * Overridden by the global `prefers-reduced-motion` rule in `tailwind.css`, which is why
 * there is no media query here.
 */
@keyframes loading-bar {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(400%);
  }
}
</style>
