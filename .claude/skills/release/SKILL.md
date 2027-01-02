---
name: release
description: "Ship this repo, in one of two modes. Use when the user wants to update the card set from the official site, or cut a versioned site release. Examples: \"the official cards are at 2,559, run the pipeline\", \"update the card data\", \"cut a release\", \"tag v2.1.0 and publish it\", \"deploy the site\""
---

# Releasing hololive-ocg-wiki

Two modes. Pick by what changed, and say which you picked before starting.

| mode | what changed | tag? | invoke |
|---|---|---|---|
| **`cards`** | the official card list published new or edited cards | **no** | `/release cards` |
| **`site`** | code, copy or UI that a visitor can see | **yes**, semver | `/release site` |

If the user's intent is ambiguous, ask. Running `cards` when they meant `site` skips the
release notes; running `site` when they meant `cards` tags data as if it were a feature.

## The model this rests on

**Card data is not a release.** The API reads D1 and R2 directly, so cards, images and card
pages go live the moment `seed` and `publish` finish, with no deploy. `/status` and `/about`
report the card count and seed date from R2 **at runtime**. That is the freshness surface,
and it is already correct without anyone editing a file.

**A deploy is only needed for the sitemap.** `packages/schema/data/card-urls.json` is
committed and baked into the static build, so new card URLs stay uncrawlable until a merge
to `main`. That is the one thing a card run must deploy.

**`/changelog` is site-only and build-time.** It imports `content/changelog.json` at build
time (`#content` alias, `nuxt.config.ts`). Do not add card-set updates to it: it would go
stale on the next seed, and it would duplicate `/status` in a worse place. A version number
in a past changelog entry is a historical record, not a live count. Leave old counts alone.

Three version numbers exist and only one is a release version:

- `content/changelog.json` — the real one, shown at `/changelog`
- `apps/web/app/constants/app.ts` `APP_VERSION` — a **frozen** deck-persistence format
  version (ADR 0006 Q11). It versions a wire format living in `localStorage` and in shared
  deck-code URLs. **Never bump it with a release**; that would strand decks in the wild.
- `apps/web/package.json` — inert, nothing imports it

---

# Mode: `cards`

Full pipeline, then deploy the sitemap. Budget hours, mostly in `scrape`.

## Resume by inspection, never from a state file

The run may already be partly done — a previous attempt, or a step the user ran by hand. Do
**not** keep a progress file. Every step reports whether it has work, so **ask the pipeline
where it is** and start from the first step with work to do:

```bash
uv run holo-data status                 # what is on disk
uv run holo-data export-translations --dry-run   # texts still waiting, per language
uv run holo-data publish --dry-run
uv run holo-data seed --dry
```

A translation job is the one thing that lives in a folder of its own. If texts are waiting,
look for an unfinished one in `~/.holo-data/translation-jobs/` before exporting again: its
replies can still be imported, as often as you like.

A state file is a second source of truth that can disagree with the filesystem. D1 is its
own diff baseline for exactly this reason (ADR 0004); follow that.

## Long steps: how to run them without losing the work

`scrape` holds all raw HTML in memory and writes `cards_raw_html.json` **only at the very
end**. Killing it loses the whole fetch. Downloaded images survive, since those are written
per file.

**Never pipe a long step to `tail` or `head`.** Python block-buffers into a pipe, so you see
nothing for an hour and cannot distinguish working from hung.

```bash
nohup uv run holo-data scrape > /tmp/holo-scrape.log 2>&1 &
# poll; \r is the progress separator
tr '\r' '\n' < /tmp/holo-scrape.log | tail -3
```

**Check nothing is already running before you start a long step.** `pgrep -f` patterns miss
these processes easily — `uv run` execs a child, so match on the venv path too:

```bash
pgrep -fl "holo-data|holo_data" | grep -v claude
```

Getting this wrong means two scrapes hammering a small operator's site at once. If a scrape
died and the card ids are already fetched, resume with `scrape --skip-ids`.

## The sequence

```bash
# 1. back up the cache FIRST — it is the one file that cannot be rebuilt
uv run holo-data backup-cache --remote

# 2. scrape (long; see above)
uv run holo-data scrape

# 3. images
uv run holo-data images

# 4. build — EXPECTED TO FAIL on a new set, see below
uv run holo-data build

# 5. export the texts to translate (free); prints the count per language and the folder
uv run holo-data export-translations

# --- CHECKPOINT: one approval, see below ---

# 6. translate (see "Translating"), import, then build for real
#    ... a fresh translator works in <folder>/job ...
uv run holo-data import-translations <folder> --model <model>
uv run holo-data export-translations --retry <folder>   # only if some were rejected
uv run holo-data normalise-cache --write
uv run holo-data check-terms --job <folder>             # repeat --job for each retry
uv run holo-data build

# 7. publish and seed
uv run holo-data verify-images
uv run holo-data publish
uv run holo-data seed --dry
uv run holo-data seed --confirm

# 8. verify, commit, deploy
make volume                  # re-selects fixtures/volume.sql from the new build
make check
```

**Step 4 failing is normal and is not a problem to route around.** New cards have no
translations, so `build` refuses to write. Read the coverage lines it prints, confirm the
failures are all `Field required` on the new cards, and continue to step 5. If it fails for
any *other* reason, stop.

The export reads the **scrape** (`transform.load_i18n()`), not `cards.json`. It has
to: `build` refuses to write a new set, so the built artifact is the *previous* set, the one
place the new strings are provably absent. Guarded by a test; do not "fix" it back.

**Read the "rules notices" lines `build` prints.** It keeps the archive of official event
rules (`pipeline/notices/archive.json`, ADR 0015) with no step of its own, but three of its
lines need a person:

- **notice text with no translation**: a passing `build` does not cover notices. Translate
  before publishing; step 5 says how many of the texts are in a notice.
- **not in this scrape, still shown as current**: the scrape could not prove the notice is
  gone. The reasons are listed. A complete scrape settles it.
- **entries not recognised**: something new on the official list with no card number. The
  cards are fine to ship. Put the entries in the checkpoint, and keep
  `pipeline/build/set-aside.json` until they are reviewed: the next `build` replaces it.

**The site's look comes along by itself** (ADR 0017). `build` also writes the card colours, the
newest set and the copy limits, and makes the soft pictures for the row; `publish` uploads them
and `seed` adds the run to the history on `/status`. None of it can stop a card update. Three
lines are worth reading:

- **the set's name is still Japanese in …**: normal before translation, since a new product's
  name is in the export like any other text. After step 6 it means a text was rejected.
- **without an image get the neutral colour**: run `images`, then `build` again.
- **approved card(s) have no depth layers here or in the bucket**: they show their plain art.
  The layers live in `~/.holo-data/depth`, on the computer that made them.

Two things stay by hand, and neither belongs in a card run. New OUR cards can get depth art with
`holo-data depth`, which needs every preview looked at. And a card the official rules limit to
fewer than 4 copies goes into `pipeline/glossary/copy-limits.json`, from the page named there.

**A passing step 4 with texts waiting in step 5 means translate anyway.** `build` does not
fail on every missing text, and would ship it as a gap (#91).

**`normalise-cache --write` is part of translating**, not a separate cleanup: a fresh
translation reintroduces the deterministic defects it fixes (non-canonical names, Thai
`เอล` → `เยล`).

## Translating

Claude Code translates, from files (ADR 0016). No key and no bill. Step 5 wrote a folder with
`job/`, which is the translator's, and `manifest.json`, which is not.

1. **Start a fresh translator in `<folder>/job`**, a new session with that as its working
   directory. Tell it: *Read INSTRUCTIONS.md and do what it says.* Not this session and not
   one in the repo: whoever has seen the existing translations copies them. For a large set,
   start one per language and add *Translate only `prompts/tc/`*, and so on.
2. **Leave the scrape, the glossary and the term list alone until the import.** It refuses
   replies to prompts that no longer match, and then the work has to be done again.
3. **Import** with the model the translator actually ran on. It is recorded on every entry,
   and nothing can check it.
4. **Retry the rejects.** The import lists each rejected or missing text with the reason.
   `export-translations --retry <folder>` writes a new job with only those: repeat from 1. If
   the translator just stopped early, let it finish and import the same folder again.
5. **Read `check-terms`** after `normalise-cache`. "Other wording" lines are usually a slip:
   correct one in `pipeline/corrections/` if it matters. "Not found" is usually fine. It is a
   report and never a reason to stop. Put the count in the run's entry in `docs/progress.md`.

### The fallback: Poe

Only when no translator can be started, and **only with the user's OK for the spend**:

```bash
uv run holo-data translate-units --dry-run --include-qa    # calls and texts
uv run holo-data translate-units --include-qa --confirm    # costs money
```

It needs `POE_API_KEY`, sends the same prompts, and replaces the export, the translator and
the import in step 6. The rest is unchanged. For scale: the full cold run was 204 calls /
1,493,321 tokens, a booster 90 calls / 322k, and 16 new FAQs 12 calls / 44k. The term list has
made each call longer since.

**Always pass `--include-qa`** here. Without it the `qa` kind is skipped, so a run whose only
new strings are FAQs reports `0 stale` while `build` keeps failing on `qa_items`.

**`make volume` is part of the run.** `fixtures/volume.sql` is selected from `build` output,
so a new set usually moves it and `make check` fails with `Generated SQL is out of date`
until it is regenerated. It is generated data, like `card-urls.json`, and commits with it.

## The one checkpoint

Everything through step 5 is free, local and reversible. Step 6 costs nothing
either, but what it writes is what goes live; step 7 writes to production. Present **one** combined checkpoint and wait for approval:

- **Texts to translate, per language** — from step 5. Say that Claude Code does it and that
  it costs nothing. If it has to be Poe, give calls and texts from its dry run instead and ask
  for that spend by name: an OK for the update is not an OK for Poe.
- **Publish** — object count and MB from `publish --dry-run`.
- **D1 writes** — the estimate from `seed --dry`, against the 100k/day free tier.
- **Event rules** — any notice that is new, returned or ended, and anything set aside.

`publish --dry-run` and `seed --dry` both refuse to run until `build` succeeds, which on a
new set is after translation. So the checkpoint can only *extrapolate* those two from the
last run in `docs/progress.md`; say so. Run both for real before `publish`, and if either
comes in far over what was approved, stop and present it again rather than proceeding.

**The OK before publishing and database writes is not optional**, even when there is nothing
to translate.

Never type `--confirm` on the user's behalf without that approval. D10 made these gates
explicit on purpose, and a skill that auto-confirms defeats the design.

## Things that are normal, and things that are not

| observation | verdict |
|---|---|
| `build` fails before translation, `Field required` on new cards | **normal** — that is step 4 |
| `build` fails on `qa_items` of **existing** cards | **normal** — new official FAQs. The export includes them |
| `build` fails but the Poe plan says `0 stale` | **you dropped `--include-qa`.** Re-run the plan with it |
| the import refuses: "nothing was written" | the scrape, glossary, term list or prompts changed since the export. Undo that, or export and translate again. Never edit the manifest |
| the import says "this is the reply to …" | two reply files were swapped. Put them right and import again, or retry |
| `seed --dry` reports hundreds of `edited` on a small set | **investigate before approving.** Diff the published `cards.json` in R2 against the build per field. On the 3,050 run it was one real upstream change: Selection Cup removed from `card_sets` on 1,000 cards (~23k rows). Real is fine; present it as its own decision, since it changes what players see |
| a few texts rejected: "the model dropped/invented N placeholder(s)" | **normal** — the mask guard working. They stay untranslated; retry just those |
| `verify-images` reports orphan WebP | **normal** if a card left the official list; `publish` only uploads referenced keys |
| `notices.json` empty / 0 current notices | **normal** — the official list may carry no rules notice. The ended ones are in `past-notices.json` |
| the official total is higher than cards + current notices | **expected if entries were set aside**: `build` and `publish` print the count. Otherwise investigate |
| `publish` refuses because a notice is not in the archive | the archive was reverted or left on another branch. Run `build` and commit it |
| PNG count one higher than the card count | **normal** — a long-standing off-by-one in the image tree, not new |
| `transform` or `build` naming an **unmapped enum value** | **STOP.** The official site printed something new. Add the mapping to `mappings.py`; do not reach for `--allow-unknown-enums`, which ships a short artifact `publish` and `seed` will refuse |
| `seed` writes wildly over its estimate | **STOP** and report |

## Committing and deploying

Two commits, separately:

1. any code fix the run required (with a test)
2. `packages/schema/data/card-urls.json` — regenerated by `build`, committed because the
   site's build has no D1 and no credentials — plus `fixtures/volume.sql` if `make volume`
   moved it, and `pipeline/notices/archive.json`, which `build` updates on most runs. That
   last one cannot be regenerated later: a notice left uncommitted is a notice lost. The same
   goes for `content/updates.json`, the update history that `seed --confirm` adds to

Then update `docs/progress.md` with the run's numbers, so the next update has a baseline.

**Do not tag.** Data is not a release.

**Check whether code rode along.** Diff the merge range and compare against this allowlist:

```
packages/schema/data/card-urls.json
fixtures/volume.sql
pipeline/notices/archive.json
content/updates.json
docs/progress.md
```

Anything else in the range means a non-data change is shipping with the cards. **Stop and
say so**, naming the files, and let the user decide whether it warrants a `site` release
afterwards. Do not silently tag it and do not silently skip it. (The allowlist is
deliberately tight: a new file appearing is exactly the case worth flagging.)

Deploy via PR — `main` will not fast-forward, the repo releases through merge commits:

```bash
gh pr create --base main --head develop --title "..." --body "..."
gh pr merge <n> --merge
```

Workers Builds deploys ~90 seconds after the merge. Then run the **verification sweep**
below, polling the sitemap until the new cards appear.

## The Discord post

After verification, **write the post and hand it to the user. Do not post it.** They post
by hand every time.

Source the numbers from `seed`'s own diff, not from memory: added, edited, the new total,
the set code. House style applies — **no em dashes, no emoji** — since it is release copy.
Keep it player-facing: how many new cards, which set, that they are searchable now. Card
counts and set codes, not row counts or token spend.

---

# Mode: `site`

## 1. Release notes come first

`docs/releases/README.md` is the authority. Each release is written **twice**, from one set
of facts:

| file | reader | register |
|---|---|---|
| `docs/releases/vX.Y.Z.md` | contributors, as the GitHub release body | what changed in the system, and why |
| `content/changelog.json` | players, rendered at `/changelog` | what changed on the site they use |

They are deliberately different text. Known gaps go in the **release body only** — a player
reading a caveat beside the fix has the fix undercut.

**House style, enforced: no em dashes and no emoji** in either file. Use commas, colons,
semicolons or separate sentences. This is narrower than the rest of the repo; `docs/adr/`
and `docs/progress.md` use both freely and are unaffected.

If the notes do not exist yet, **draft both files** from the commit range
(`git log --oneline <last-tag>..HEAD`), show the user the diff, and **wait**. They must edit
and commit them before anything is tagged. Do not tag notes the user has not read.

Pick the version by what changed: patch for fixes only, minor for anything added.

## 2. Verify, merge, tag, publish

```bash
make check
make check-site          # site-specific; cards mode does not need it

gh pr create --base main --head develop --title "..." --body "..."
gh pr merge <n> --merge

git checkout main && git pull
git tag -a vX.Y.Z -m "vX.Y.Z: <title>"
git push origin vX.Y.Z

gh release create vX.Y.Z \
  --title "vX.Y.Z: <title>" \
  --notes-file docs/releases/vX.Y.Z.md \
  --latest
```

Merge **before** tagging: the tag must point at a commit on `main` that already contains
everything the notes claim, including `/changelog` rendering the matching entry.

`gh release create` notifies everyone watching the repo. It is the outward-facing step —
confirm with the user before running it. Add `--draft` to stage it invisibly first.

Then run the verification sweep, and offer to draft a Discord post as in `cards` mode.

---

# The verification sweep

Run after every deploy, in both modes. Poll until the deploy lands (~90s), then check all of
it. **On failure, stop and report. Never roll back automatically** — the failure mode is
"deployed but wrong", and unwinding that unattended can make it worse.

```bash
API=https://hololive-ocg-wiki.tskrlabs.com

curl -s "$API/api/health"                                    # {"ok":true}
curl -s "$API/api/status"  | jq '.counts.total'              # the new card count
curl -s "$API/api/info"    | jq '.contents | length'         # 3
curl -s "$API/api/notices" | jq '.notices | length'          # current event rules only
curl -s "$API/api/notices/past" | jq '.notices | length'     # ended ones, never shrinks
curl -s "$API/api/cards/search?q=フブキ" | jq '.cards|length' # grows with the set
curl -s "$API/api/filter-options?locale=en" | jq '.names|length'
curl -s "$API/api/spotlight" | jq '.featured.code, .featured.name.en'   # the newest set
curl -s "$API/api/card-tints" | jq '.tints|length'           # equals the card count
curl -s "$API/api/updates" | jq '.updates[0].date'           # this run
curl -s -o /dev/null -w '%{http_code}\n' "$API/api/cards/search?q=a%20AND"   # 200, not 500

curl -s -o /dev/null -w '%{http_code}\n' "$API/en/"                          # 200
curl -s -o /dev/null -w '%{http_code}\n' "$API/en/card/<set>/<stem>"         # 200
curl -s -o /dev/null -w '%{http_code}\n' "$API/en/card/<set>/NOPE"           # 404
curl -s "$API/en/card/<set>/<stem>" | grep -o 'og:title[^>]*'                # injected

curl -s "$API/__sitemap__/en-US.xml" | grep -c '<url>'       # grew
curl -s "$API/robots.txt" | head -3                          # Allow: /
```

## Confirming a deploy landed: use the build timestamp, not chunk greps

**The reliable check**, and the only one to reach for first:

```bash
curl -s "$API/_nuxt/builds/latest.json"     # {"id":"…","timestamp":1787150366721}
```

`timestamp` is milliseconds; convert it and compare to the merge time. A build newer than
the merge means the deploy landed. Workers Builds takes ~50 to 90 seconds.

**Three plausible checks that are all wrong**, each of which cost real time on the v2.0.1
release:

- **Chunk filenames repeat across builds**, and are served `cache-control: immutable` for a
  year. Fetching a name you found in the *local* build can return a CDN `HIT` on the old
  bytes, which looks exactly like "the deploy did not land".
- **A missing chunk returns the SPA fallback HTML**, with `content-type: text/javascript`
  and HTTP 200. A grep then searches a 6.6 KB HTML page and reports "not found" forever. If
  a chunk body is ~6.6 KB and starts with `<!DOCTYPE`, that is what happened.
- **Page components are lazily imported**, so they appear in no `<link modulepreload>` and
  crawling the entry chunk's dep map does not reach them.

To confirm a specific string of *copy* is live, read the route table out of the entry chunk
to get the page component's real name, then grep that one file:

```bash
curl -s "$API/en/changelog" | grep -oE '_nuxt/[A-Za-z0-9_-]+\.js' | sort -u   # entry chunks
curl -s "$API/_nuxt/<entry>.js" | grep -o 'changelog___en[^}]*'               # -> 5gR7uFX3.js
curl -s "$API/_nuxt/5gR7uFX3.js" | grep -c "<the new copy>"
```

**Sanity-check any negative result** by searching for a string you know is already live (the
*previous* release's title). If that is missing too, the method is broken, not the deploy.

**Check `noindex` correctly.** A naive `grep -c noindex` returns 1 on every healthy page:
the string appears inside an inert `robotsDisabledValue` config blob in the bundle. Check
the real directives instead — both should be empty:

```bash
curl -s  "$API/en/card/<set>/<stem>" | grep -oE '<meta[^>]*name="robots"[^>]*>'
curl -sI "$API/en/card/<set>/<stem>" | grep -i 'x-robots-tag'
```

## Optional, and never automatic

`verify-images --remote` is the only check that catches **wrong** artwork — it re-fetches
every image from the official site and compares bytes. It once found 12 stale images the
coverage check called fine (F-012). It is also ~2,560 requests to a small operator's site.

After a set that added images, **mention it and let the user decide.** Do not run it by
default, and never in a loop.

---

# Reference

- `docs/releases/README.md` — the release convention and house style
- `docs/progress.md` — the working log; every run's numbers go here
- `pipeline/README.md` — the pipeline's own gotchas
- `docs/agents/release.md` — why this skill is shaped the way it is
- **Never add GitHub Actions.** Verification is local (`make check`); the maintainer has had
  an account banned over Actions usage. Workers Builds is unaffected: it runs on Cloudflare
  and GitHub only sends a webhook.
