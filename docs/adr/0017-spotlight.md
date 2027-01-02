# ADR 0017 — Spotlight: the card is the event

**Status:** the card effects are built; **the rest is paused** while the maintainer tunes the
design (2027-01-02). The whole redesign will ship as one release, not in the two steps below
**Date:** 2027-01-02
**Amends:** [ADR 0009](0009-ui-rework.md) D23 now; D3, D10, D12, D15, D18 and D21 in step 2

## Context

ADR 0009 made the site clear and quiet: no accent colour, and nothing that moves except a
200 ms dialog fade. Three directions for what comes next were drawn as working mockups with
real cards, and the maintainer picked **Spotlight**: the card in front of you is lit, it moves
like a card, and the page takes its colour from the art.

That is a large change, so it was split in two. The movement came first, on today's layout,
because it can be judged on a real phone without touching how anyone finds a card. The two are
still built in that order, on one branch, and released together.

## Decisions

### D1. Two steps

| | Step 1, this change | Step 2, not started |
|---|---|---|
| What | A card grows out of its tile and back; foil on the opened card; calm version; fonts ready early | Newest-set row, bottom bar, coloured light, large type, one page per card, an add control on the opened card |
| Layout, colours, fonts, filters, decks, URLs, metadata | unchanged | changes |
| Needs the pipeline or API | no | yes, see below |

### D2. The morph hangs off the router, and the dialog stays

ADR 0009 D15 holds: the dialog owns the URL. So a tile, Close, Escape, back, forward and a back
swipe are all one navigation between a list and a card, and `plugins/card-morph.client.ts`
handles them in one place (`composables/cardMorph.ts` does the work).

| Situation | What plays |
|---|---|
| View transitions (Chrome 111, Safari 18, Firefox 144) | the tile's art becomes the dialog's art |
| No view transitions | a copy of the art flies between the two, one `transform` animation |
| The browser animated the back swipe itself (`hasUAVisualTransition`) | nothing, the swipe was the animation |
| Reduced motion | a 0.12 s cross-fade; nothing travels |
| The card is scrolled out of the dialog, or its tile is off screen | the page cross-fades, the card does not move |

Nuxt's own view-transition switch is not used. It animates every route change, and it finishes
before the grid has its scroll offset back.

**D23 is amended, not dropped.** Grid *updates* still do not animate, for the same reason:
nodes are recycled. One tile is named for one transition, at the moment of the click.

### D3. Nothing in the swap may wait for a frame

While a view transition updates the page the browser stops rendering: no
`requestAnimationFrame`, no `ResizeObserver`, no CSS transition ticks. Closing a card mounts a
fresh grid and restores its scroll (#59), and that waited for all three. So now:

- the grid measures itself on mount when it is coming back from a card, starting from its last
  width, and restores with flushes and timers;
- the dialog opens from what the list already knows, and the Q&A follows from the single-card
  request, which used to come first;
- the morph's guard runs after Nuxt's `navigation-repaint` guard, which waits 100 ms for a
  frame;
- a card morphs only if it is already in memory. The screen is frozen during the swap, so
  going forward to a card that has to be fetched opens it plainly when the answer arrives;
- under reduced motion transitions are 0 s during the swap. The global rule's 0.01 ms applies
  to *every* property, so the grid's height was an animation waiting for a first tick.

**Nor can a tap reach the page while a card moves.** For the 0.4 s of a view transition the
browser sends every press to `<html>`, whatever `pointer-events` says. So:

- the dialog ignores a press that began during the move; it took the second half of a double
  tap for a press outside, and closed the card the first half had opened;
- a tap on the list while a card shrinks back ends the movement and is repeated on the tile it
  was aimed at. WebKit sends no click for such a tap, only the press and the release.

### D4. Foil strength is the card's rarity

| Level | Rarities |
|---|---|
| none | C, U, OC, P, S |
| light | R, SY |
| medium | RR, SR, OSR |
| full | UR, SEC, OUR, HR |

Every opened card tilts. The rainbow and the light follow a mouse, or a sideways drag on touch
(up and down still scrolls, two fingers still zoom, and while zoomed in a drag moves the page
and the foil waits). Without either there is one pass of light on opening and, where
CSS has scroll timelines, a shine that crosses the card as it scrolls. Reduced motion gets a
still highlight.

`P`, `S` and `OC` cover both plain and foil printings under one code, so they get none. The
table is typed against the contract: a new rarity fails `make check` until it has a level.

Only the opened card carries foil, and only while it is in use. Only `transform` and `opacity`
animate.

### D5. The card view's fonts load while the page is idle

The first card opened used to fetch 118 to 231 KB of fonts in 2 to 6 files, in every language
measured but Chinese. A hidden sample of the characters on the first six cards now does that at
idle, and opening a card fetches none. It costs 62 to 416 KB for a reader who never opens a
card, so it is skipped when the browser asks to save data.

`RecycleScroller` stays. With all 3,337 tiles in the page the mockup scrolled at about 12
frames a second on a slowed CPU.

## Measured

The built site with the full card list, Chromium 161 on an Apple M1, 390 x 844 at 3x, CPU
slowed. Medians of 5 or 6, develop → this change.

| | 4x | 6x |
|---|---|---|
| Tap until the opening card moves | 155 → 106 ms | 195 → 136 ms |
| Tap until the closing card moves | 94 → 145 ms | 161 → 216 ms |
| Frames dropped, scrolling the grid | 0 → 0.2% | 1.4 → 1.1% |
| Frames dropped, dragging the foil (new) | 0% | 0 to 0.7% |

Closing costs about 50 ms: the grid is built before the card moves, where it used to appear
around it. Opening is faster because it no longer waits for a request, and the real gain is
larger, since these runs answered that request from memory.

## Step 2: what it replaces in ADR 0009

| Decision | Step 2 |
|---|---|
| D3 no accent colour, Inter | hue from the card's art; type becomes Mona Sans |
| D10 280px filter rail | a filter dialog opened from the bottom bar |
| D12 inner scroll area | the document scrolls |
| D15 dialog, and a page when opened cold | one container, the page |
| D18 deck panel pushes the grid | a small hand of cards, and a deck page |
| D21, D28 header | two links; the rest moves to the bottom bar |

D4 stays: no state is shown by colour alone. So do D1, D6 to D9, D11, D13, D14, D16, D17, D22,
D25 and D26.

Step 2 also adds **an add control on the opened card**. Today only tiles and the deck panel can
add; step 1 leaves deck building alone.

## Step 2: what it needs from the pipeline and API

None of this exists yet, and none is built here.

1. **Card colours.** Two hue and chroma pairs per card, calculated from the art by the
   pipeline. As one static JSON file in R2 that is about 137 KB before compression for 3,337
   cards, with no schema change and no reseed.
2. **The newest set.** Nothing says which it is: `filter-options` lists set codes
   alphabetically and cards carry no release date. One value the pipeline writes to R2, such as
   `featured_set`, is enough.
3. **That set's name.** The label for hBP10 is still Japanese in the English and Chinese filter
   options, while the event rules already have "Booster Pack Glory Echo".
4. **Newest first**, if the whole list should open that way. `/api/cards/filter` always sorts
   by card number. A sort option has a read cost to measure first; showing the newest set above
   the list needs only `set_code`, which works today.

## Consequences

- **Anything that mounts with the grid must not wait for a frame** on the way back from a card.
  `tests/component.test.ts` and `tests/card-morph.test.ts` fail if it does.
- **Keyboard focus now returns to the tile in Firefox and WebKit.** It did not before:
  `RecycleScroller` moves its nodes about 300 ms after mounting and a moved node loses focus.
- **The list is still unmounted behind an open card**, so the page behind the dialog is empty,
  as before. Step 2's single container makes that moot.

## Alternatives considered

**Keep the grid alive behind the dialog** (`<NuxtPage keepalive>` or a child route). Closing
would be cheaper, but a child route mounts the grid under every cold card page (#59), and step 2
removes the dialog.

**An animation library.** Everything here is a browser feature with a small fallback.

**An effects switch on the site.** The system setting is respected; a second switch is a
layout question for step 2.
