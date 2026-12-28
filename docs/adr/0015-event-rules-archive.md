# ADR 0015 — Event rules: an archive of the official rules notices

**Status:** accepted
**Date:** 2026-12-28
**Builds on:** [F-020](../archive/findings.md#f-020) (a notice is not a card),
[ADR 0012](0012-committed-translation-corrections.md) (corrections),
[ADR 0014](0014-deck-card-references.md) (official ids are not identities)
**Closes:** [#103](https://github.com/tskrlabs/hololive-ocg-wiki/issues/103)

## Context

The official card list carries rules notices: which products are legal for an event. F-020
split them from cards and served them, and no page ever read them. `notices.json` was also
rebuilt from the current list on every run, so a notice was gone as soon as its event ended.
By December 2026 three had gone, and nothing in the repo recorded what they said.

## Decision

### D1 — the archive is a committed file, written by `build`

`pipeline/notices/archive.json` holds every notice: image key, Japanese text, translations,
event name, first and last day seen, and the day it was found gone.

Git because it must survive a fresh clone and a lost scrape, and because nothing can rebuild
it. `build` because it already runs in every card update; a command of its own would be a
step to forget, and forgetting it loses a notice for good. It is written even when the build
then fails on a card, so one sighting is enough.

Images are not committed. They are in R2 like every other image, `publish` never deletes,
and `publish` refuses to run if a notice's image is neither local nor in the bucket.

### D2 — identity is the image key plus the Japanese text

Not the official id: the site has given 82 ids to different cards before. Not the image key
alone: new rules behind an old picture would overwrite the old rules. The cost is that a
reworded notice becomes two entries, which loses nothing.

### D3 — ending a notice needs proof

Adding takes one sighting. Ending takes all of: every list page loaded, the ids add up to the
total the official site prints (検索結果…件), every entry page was read, the build passed, and
nothing was set aside. `scrape` records the first three in `scrape_report.json`. Otherwise
the notice stays current and `build` says why.

A set-aside entry blocks ending because it may be the same notice in a new format.

### D4 — current and past are separate artifacts

`notices.json` holds only what is on the official list, one entry per official entry.
`past-notices.json` holds the rest, at `/api/notices/past`.

The Worker streams `notices.json` without reading it, so a single file with an "ended" flag
would have put ended notices in `/api/notices` for every caller, including through a Worker
deployed before the flag existed. The length of `notices` is also used outside this repo, as
cards plus current notices should equal the official total.

### D5 — an unrecognised entry is set aside, not fatal

An entry with no card number that is not a known notice is left out, listed by `build` and
`publish`, and written to `build/set-aside.json`. Real cards continue.

Three things still stop the build, because each may be a real card: an entry with a card
number that fails validation, a page that did not load, and an image key already published
as a card that has lost its number. Without the last, a markup change that broke number
parsing would set aside the entire card set and pass.

This also closes a hole. `build` routed on card type alone, so a bare `サポート` entry *with*
a number became a notice and its number was dropped. F-020 believed the contract caught that.

### D6 — the text is shown, never interpreted

The legal-card filter keeps using the official `card_sets` tags. Notice text is displayed
with the Japanese beside it and is not parsed into a rule.

## Consequences

- A card update commits one more file. The `cards` allowlist in the release skill has it.
- `last_seen` moves on every complete scrape, so the file changes on most runs.
- The three lost notices were recovered. The translation caches store the SHA-256 of each
  Japanese source, so a reconstructed text could be checked exactly, and all three match.
  Their dates come from the run log. Two official ids were never recorded and are left out.
- `make check` fails if an archived notice is missing a translation.

## Not decided here

A deck-legality check, and a saved list of legal cards per event.
