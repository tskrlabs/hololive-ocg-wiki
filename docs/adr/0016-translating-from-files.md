# ADR 0016 — Claude Code translates card updates, from files and with a term list

**Status:** accepted
**Date:** 2027-01-02
**Builds on:** [ADR 0008](0008-content-addressed-translations.md) (the cache, masking and
prompts, all unchanged), [ADR 0012](0012-committed-translation-corrections.md) (`manual`)
**Amends:** D10 in [`v2-plan.md`](../v2-plan.md): translating a card update no longer spends
money, so it needs no `--confirm`

## Context

Card text was translated by GPT-5.4 through the Poe API. A blind comparison on 30 cards in
all six languages led the maintainer to choose Claude for new cards.

The same test measured a second problem. The live text has no fixed vocabulary: in
Traditional Chinese デッキ is `牌庫` on 1,180 card pages, `牌組` on 513 and `牌堆` on 88.
Names are settled by masking and the glossary, but nothing settled the game's own terms.
Claude was consistent with itself, and differed from the main live wording for about half of
the 37 terms in Traditional Chinese, so new cards would have added one more variant.

## Decision

### D1 — The translator works on files, not through an API

`export-translations` writes one prompt per batch. A Claude Code session started in that
folder writes the replies. `import-translations` checks them and fills the cache. No key, no
bill, and the pipeline still decides what is sent and what is accepted.

The translator's folder is outside the repo and holds prompts, instructions and an empty
place for replies. Started inside the repo, it could read the existing translations.

### D2 — A reply cannot attach to the wrong text

An API reply belongs to its request. A file does not, and every batch used to number its
strings from 0, so two swapped files would both have parsed. Two things replace that tie:

- each id carries a fingerprint of its text, its language and the names behind its
  placeholders, so a reply from another batch matches nothing;
- the manifest pins the glossary, the term list and a hash of every prompt. The import
  rebuilds each prompt from today's data and refuses everything if one differs.

Strings added since the export are not a mismatch. They were never in the job.

One bad or missing reply costs only its own strings, and `--retry` exports just those. Only
strings still waiting are written, so a `manual` entry, or anything translated meanwhile,
stands.

### D3 — Each new entry records its model

`model` is optional. Entries from before have none, and stay that way: their origin is known
only by inference, and a guess written down would look like a fact. They are saved back byte
for byte.

An older checkout that saves the cache drops the field. Run the pipeline from a checkout that
has this change.

### D4 — One wording per term: the one on the most card pages

`glossary/terms.json` holds 37 terms in six languages. The wording for each is the live one
on the most card pages, Q&A included, **even where the site's own menus say something else**.
The maintainer's decision: a new card should read like most of the cards beside it.

A file rather than a rule in code, so that a player can correct a term in a one-line PR. It
keeps the alternatives with their page counts, which is both the evidence for the choice and
what the check looks for. `tie` marks a choice the counts did not make:
there are four, and the maintainer decided them.

Counted on 2027-01-02, with the old Q&A already re-translated in every language but Thai,
because that is the text new cards will stand beside. Each exact wording is counted on its
own: two spellings of one word are never added together.

Existing text is not changed. It stays mixed until someone decides to clean it up.

### D5 — The list goes into every prompt, and a check reads the result

A prompt can be ignored, so `check-terms` reports new text that words a term differently. It
only reports. A term can be left out for good reason, and refusing those replies would cost
more good translations than it saved.

### D6 — Poe stays as the fallback, with the same prompts

`translate-units` still works, still needs its key and still needs `--confirm`. It gets the
term list too. The list exists so that new cards agree with the old ones, and a fallback run
that ignored it would bring the drift back. The cost is a longer prompt, and that prompt has
not been tried on GPT-5.4.

### D7 — Korean particles are chosen when the name is put back

Many Korean particles depend on how the word before them ends, and a translator sees only a
placeholder. A careful one writes both forms, `[[N0]]을(를)`; the live text picked one and is
wrong in about four of ten places after a name that ends in a Korean letter. `unmask` knows
the name, so it chooses (`translate/particles.py`), for both paths.

Names in Latin letters need a reading. A short list covers the ones every reader ends the same
way; the rest keep both forms, because a wrong particle is worse than a clumsy one.

Only text being written is touched. Correcting the live text is a separate decision.

### D8 — `normalise-cache` reads the scrape as well as the build

It runs after the import and before `build`, and `build` cannot write a new set until that set
is translated. Reading the build alone, its rules for quoted names passed over exactly the new
text.

## Consequences

- An update needs a translator to be started and watched. The import makes a half-finished
  job safe, not unattended.
- No token count reaches the pipeline. The release checkpoint shows texts per language.
- Changing the glossary, the term list or the prompts between export and import means
  exporting again.
- Both paths now refuse an empty translation, an id used twice, unexpected Q&A fields and a
  changed `related_cards`.

## Not decided here

Re-translating or cleaning up existing cards, Korean particles in them included, retiring the per-card `translate` command, and
rewriting the prompts for Claude. They are still the ones calibrated on GPT-5.4.
