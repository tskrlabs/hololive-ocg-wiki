# Demo scripts

Ways to see what `make dev` cannot show on its own.

## `phone-preview.mjs` — the site on a real phone, with the real cards

```bash
make phone        # builds the site, then prints the address to open on the phone
```

The phone has to be on the same network, and the computer's firewall has to allow Node. Cards
come from the live site's public API, read only: nothing can be written and no credentials are
used. `PORT=3200 make phone` if 3100 is taken.

To judge the card effects (ADR 0017), open these from the grid rather than by link:

| Foil | Cards |
|---|---|
| strongest | `hBP01-006` SEC, `hBP01-007` SEC: dark art shows foil best |
| medium | `hBP01-014` RR |
| lightest | `hBP01-020` R |
| none, tilt only | `hBP01-011` C |

Set the filter **Set code** to hBP01 to have them all near each other. Drag sideways on the
opened card for the foil; scroll it for the shine.

## `demo-legacy-deck.js` — the ADR 0014 deck migration

Plants a pre-migration, id-keyed deck in `localStorage`. Needed because there is no longer
any way to *create* one: decks are written as `image-key` from the moment they are made, so
without seeding one by hand the migration has nothing to act on and the demo shows nothing.

```bash
make dev          # API on :8787 (local D1 + fixtures), site on :3000
```

Open **http://localhost:3000** — port 3000, not 8787. `:8787` serves a stale static build,
not the live source, so a change made now will not appear there.

Paste `demo-legacy-deck.js` into the browser console, then **reload**.

### What to look for

| # | expected | why it matters |
|---|---|---|
| 1 | a toast: *Updated 1 deck(s) to the latest card numbering.* | the migration ran, and said so once — reload again and it must **not** reappear |
| 2 | `localStorage["hololive-ocg-wiki-decks.pre-image-key"]` holds the original | the eager migration touches every saved deck at once, so the pre-state is kept |
| 3 | the stored deck now holds `image_key`s and `cardRefFormat: "image-key"` | the format actually moved, rather than being translated on every read |
| 4 | **two kinds of placeholder tile**, not a silently shorter deck | a dropped card in a 50-card deck is invisible; only the user knows what was meant |
| 5 | the same tiles on the **deck detail page**, not only in the panel | the full deck view is where a missing card is most noticeable |

On (4), the two cases read differently on purpose:

- **id 2582** resolves to an `hEB01` key the local fixtures do not carry, so it renders as a
  *nameable* miss: it shows `hBP01-051` (read out of the key) and links to browse `hBP01`.
  That is the shape a card withdrawn from the official list would take.
- **id 999999** is in no snapshot at all and carries no card number, so there is nothing to
  suggest. It says the card cannot be identified instead of guessing.

The link is `?set_code=`, the one filter with a URL (ADR 0010). There is no `?q=` to link
to — filter state is otherwise in-memory only — so the card number is also rendered as
select-all text, to paste into the search box.

**Turn on edit mode to see the remove button.** It is gated like the add/remove controls on
a real tile: outside edit mode the deck is being read, not changed. Removal is the only way
a user can get an unresolved slot out of a deck, since every other control needs a `Card` to
choose a section and this slot has none.

Check the set link both ways, because they broke differently:

- from the **deck panel** on the listing page (the page is already mounted, so nothing
  re-runs setup)
- from the **deck detail page** (setup re-runs, but the grid had already fetched)

Check 2 and 3 in the console:

```js
JSON.parse(localStorage.getItem("hololive-ocg-wiki-decks"))[0]
JSON.parse(localStorage.getItem("hololive-ocg-wiki-decks.pre-image-key"))[0]
```

### Seeing the actual bug, locally

The renumbering is the whole point, and it is visible in the stored data even though the
fixture set cannot render the card. After reloading, run:

```js
JSON.parse(localStorage.getItem("hololive-ocg-wiki-decks"))[0].mainCardIds
JSON.parse(localStorage.getItem("hololive-ocg-wiki-decks.pre-image-key"))[0].mainCardIds
```

The backup holds `"2582"`. The migrated deck holds `hEB01/hBP01-051_UR_02` — the card that
id **meant when the deck was saved**. In the current data that same id means
`hEB01/hEB01-007_SR`, a different card entirely.

That gap is the bug: without the migration the deck resolves cleanly to the wrong card, with
no error, no empty slot, and nothing for a player to notice.

### What the local demo cannot show

The fixture database is 34 cards, all `hSD01`/`hBP01`, so the `hEB01` key above has no local
artwork and renders as a placeholder alongside the genuinely unknown `999999`. Expected, not
a bug — locally this proves the migration (toast, backup, format change, surviving slots).
Seeing 2582 render as the *right card* needs the real dataset, i.e. production after the
seed.

### Reset

```js
localStorage.removeItem("hololive-ocg-wiki-decks");
localStorage.removeItem("hololive-ocg-wiki-decks.pre-image-key");
```
