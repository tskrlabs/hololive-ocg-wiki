"""Deterministic spelling fixes applied to cached translations, with no API call.

Some defects are not translation *judgements* — they are one word spelled several ways by
the same model in the same run. #28 is the case this exists for: `エール`, the game's cheer
resource, came back from the Thai run as four different strings, one of which
(`เอール`) is Thai `เอ` followed by katakana `ール` and is not a word in any language.

The glossary already settles the term — all six cheer cards render it `เยล` (`黄エール`
-> `เยลสีเหลือง`) — but the glossary only masks *card names*, so nothing constrains the
same word appearing mid-sentence in an effect. This module is that constraint, applied
after the fact.

## Why rewrite the cache rather than re-translate

A re-translation costs an API call per batch and would not fix it: the model produced the
inconsistency in the first place, and nothing about a second run makes it choose one
spelling. A rewrite is deterministic, free, reviewable as a diff, and re-runnable.

**This was measured, not assumed.** The 2026-08-21 Thai Q&A re-translation (#28) produced
608 fresh units under the current prompt, and the model reproduced all four `เอール`
variants in them — 93 new occurrences of the mixed-script form alone, plus 68 of `เอล`.
So a re-translation does not retire this module; it refills it.

⚠️ **Which makes `normalise-cache` a required step *after* every `translate-units` run,
not a one-off cleanup.** Skip it and a run silently reintroduces the defect it was meant
to fix.

## Why an ordered list rather than a regex alternation

The variants nest — `เอล` is a prefix of `เอลล์` and a substring of `เอール`. Applying the
short one first would leave `ล์` or `ール` stranded, producing a *fifth* variant rather
than fixing the four. Longest-first is the same rule `mask_table` uses, for the same
reason.

## Four kinds of rule, and why they are separate

`RULES` is per-locale literal substitution — one word spelled several ways, where the right
answer is a constant.

`GLOBAL_PATTERNS` is regex, every locale. It exists for the bracket defect (#27): the source
writes card references in CJK angle brackets **6,804 times and ASCII `<>` zero times**, so an
ASCII `<X>` in a translation is always model output. That one is not cosmetic —
`CardDataDetailBlocks.vue` renders `ability_text` through `v-html`, so a browser parses
`<Hakui Koyori>` as an unknown tag and **drops the name from the page**. 54 character names
were invisible on 24 live card pages before this rule existed.

Quote substitution is neither: it needs the *cache*, not a constant. A card's rules text
quotes another card's skill or art name in `「…」`, and the model sometimes leaves it in
Japanese while the same string has a canonical translation one entry away. The fix is to look
that answer up rather than to hard-code it, so it lives in `substitute_quotes` and takes the
unit map as an argument.

`RENAMED` is names whose glossary spelling was decided *after* cards printing them had been
translated (#106). The glossary only acts at translation time, so without this a new
decision never reaches text already in the cache. It needs the Japanese source as well as
the translation, because the wrong spellings are unbounded: `〈熱千めら〉` had come back as
seven different names in English alone. See `rename`.

The fifth is in its own module: a Q&A quoting a card's skill uses the name that card shows.
See `quoted_names`.

## The guard that matters

**`โนเอล` is Shirogane Noel.** A blind `เอล` -> `เยล` turns her into `โนเยล` in nine
places. The glossary says `白銀ノエル` -> `ชิโรกาเนะ โนเอล`, so this is not a judgement
call — it is a name the rewrite must not touch.

`PROTECTED` is the mechanism, and it works by *substitution*: the phrase is replaced by a
sentinel before any rule runs, so it is invisible while they execute — a rule cannot match
inside it, and cannot match across its boundary either. `normalise_locale`'s before/after
count is a backstop for a rule that damages a phrase some other way, not the thing doing
the protecting.

⚠️ Which means the list is load-bearing and the guard cannot cover for it: **delete an
entry from `PROTECTED` and the corruption becomes silent**, because there is no longer
anything to count. `test_removing_a_protection_is_what_the_guard_cannot_see` pins that
blind spot deliberately, and `test_shirogane_noel_is_protected` fails if this specific
name is ever dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import quoted_names

# Fields of a structured (Q&A) unit that carry prose. Mirrors `masking.MASKABLE_FIELDS`
# and exists for the same reason: `title` is a question number and `related_cards` is
# source markup the site parses.
PROSE_FIELDS = ("question", "answer")

#: Strings that must survive a rewrite untouched, because a rule would otherwise corrupt
#: them. Substituted out before the rules run and restored after — the same shape as
#: masking, at a much smaller scale.
PROTECTED: dict[str, tuple[str, ...]] = {
    # Shirogane Noel. `เอล` -> `เยล` would make her `โนเยล` in 9 places.
    "th": ("โนเอล",),
}

#: `locale -> [(wrong, right), ...]`. **A rule must never precede one it is a prefix of.**
#:
#: Not simply "longest first", which is what `mask_table` needs and what this looked like
#: it needed: `เอลล์` is 5 codepoints and `เอール` is 4, so length ordering would put the
#: 5 first and say nothing useful — they do not overlap at all. The property that actually
#: matters is prefix containment, and there is exactly one pair with it: `เอล` ⊂ `เอลล์`.
#: Running the short one first would leave `ล์` stranded, producing `เยลล์` — a *fifth*
#: spelling rather than a fix. `test_no_rule_precedes_one_it_is_a_prefix_of` pins it.
RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "th": (
        # Thai `เอ` + katakana `ール` — the clearest defect of the four. Every occurrence
        # is byte-identical, so it is one systematic slip rather than N judgements.
        ("เอール", "เยล"),
        # A final `ล์` on the same word. Must precede the bare form below.
        ("เอลล์", "เยล"),
        ("เอล", "เยล"),
    ),
}

#: The same, for Q&A only. Japanese the Chinese runs leave standing in the middle of a ruling
#: (#81), where the cards have settled on a word: `推Holomen` 88 times against 30 for
#: `推しHolomen`, `應援` 435 against 2. Not applied to card text, which is not ours to restyle
#: in passing. No Chinese card name contains either string, so a quoted name is safe.
QA_RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "tc": (("推し", "推"), ("エール", "應援")),
}

#: Regex rewrites applied to **every** locale, as `(pattern, replacement, label)`.
#:
#: The label is what a report names, since a compiled pattern reads badly in a diff.
#:
#: **The bracket rule is a rendering fix, not a tidy-up.** `ability_text` reaches the page
#: through `v-html` (`CardDataDetailBlocks.vue`), so an ASCII `<Hakui Koyori>` is parsed as
#: an unknown HTML tag and silently dropped — the rule then reads "attached to 1st or
#: higher" with no name at all. `〈` and `〉` are not HTML metacharacters and render.
#:
#: The inner match is bounded (`{1,40}`, no `<>` inside) so a stray bracket cannot swallow a
#: sentence. Measured before writing it: every `<` in the cache already forms a closed pair,
#: in all six locales, so the bound is a guard against future data rather than current.
GLOBAL_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"<([^<>]{1,40})>"),
        r"〈\1〉",
        "<X> -> 〈X〉 (a card reference the model rendered in ASCII)",
    ),
)

#: Names (glossary keys) whose cached translations predate their glossary spelling.
#:
#: **A list, not "every name in the glossary", on purpose.** About a thousand `〈…〉` names per
#: locale are still in Japanese in older rules text. Rewriting those is a decision about
#: thousands of rows, not a side effect of correcting two characters.
#:
#: An entry can stay once applied: the pass finds nothing to change the second time.
RENAMED: tuple[str, ...] = (
    "ラオーラ・パンテーラ",
    "春先のどか",
    "火威青",
    "熱千めら",
    "熱千めらの拍子木",
    "百灯キョーコ",
    "百灯キョーコの拡声器",
    "鈴鳴つづり",
    "鈴鳴つづりのライフル",
    "響咲リオナ",
)

#: How a card name is cited in rules text, in the source and in every translation.
_CITED = re.compile(r"〈([^〈〉]+)〉")

#: The card number a citation usually follows: `hBP08-019〈…〉`. Never translated.
_NUMBER_BEFORE = re.compile(r"([A-Za-z]+\d*-\d+)\s*$")

#: The bracket a card reference is written with in the source, and the only correct one.
QUOTE_OPEN, QUOTE_CLOSE = "「", "」"

# `\x00` is not in any translation and cannot be produced by the rules, so it is safe as
# a placeholder. Indexed, because a locale may protect more than one string.
_SENTINEL = "\x00{}\x00"


@dataclass
class NormaliseReport:
    """What a normalisation pass did, for review before it is saved."""

    locale: str
    entries_changed: int = 0
    #: `(wrong, right) -> count`. Keyed on the rule rather than the string, so a
    #: report says which rule fired rather than only that something changed.
    replacements: dict[tuple[str, str], int] = field(default_factory=dict)
    examples: list[tuple[str, str]] = field(default_factory=list)
    #: Keys that cite a renamed character but could not be rewritten safely.
    unresolved: list[str] = field(default_factory=list)
    #: `(key, Japanese name)` for each skill a Q&A quotes that could not be paired safely.
    unpaired: list[tuple[str, str]] = field(default_factory=list)

    @property
    def total_replacements(self) -> int:
        return sum(self.replacements.values())

    def lines(self) -> list[str]:
        if not self.replacements:
            return [f"{self.locale}: nothing to normalise"]

        out = [
            f"{self.locale}: {self.total_replacements} replacement(s) "
            f"across {self.entries_changed} cache entr(ies)"
        ]
        out.extend(
            f"    {count:4d}  {wrong!r} -> {right!r}"
            for (wrong, right), count in sorted(
                self.replacements.items(), key=lambda kv: -kv[1]
            )
        )
        for before, after in self.examples[:3]:
            out.append(f"    before: {before}")
            out.append(f"    after : {after}")
        return out


def normalise_text(text: str, locale: str) -> tuple[str, dict[tuple[str, str], int]]:
    """Apply one locale's rules, plus the global patterns, to one string.

    Returns the rewritten text and a count per rule, so a caller can report what it did
    rather than only that it did something.

    Both rule kinds run **inside** the protected substitution, so a protected phrase is
    invisible to a regex for the same reason it is invisible to a literal rule: it is not
    in the string while they execute.
    """
    rules = RULES.get(locale, ())
    if not text or (not rules and not GLOBAL_PATTERNS):
        return text, {}

    protected = PROTECTED.get(locale, ())
    working = text
    for index, phrase in enumerate(protected):
        working = working.replace(phrase, _SENTINEL.format(index))

    counts: dict[tuple[str, str], int] = {}
    for wrong, right in rules:
        found = working.count(wrong)
        if found:
            counts[(wrong, right)] = found
            working = working.replace(wrong, right)

    for pattern, replacement, label in GLOBAL_PATTERNS:
        working, found = pattern.subn(replacement, working)
        if found:
            counts[(label, "")] = counts.get((label, ""), 0) + found

    for index, phrase in enumerate(protected):
        working = working.replace(_SENTINEL.format(index), phrase)

    return working, counts


#: Label a quote substitution reports under. One label rather than one per string: a
#: report naming 19 individual names would bury the count that matters.
QUOTE_LABEL = "「name」 -> the canonical translation already in the cache"


def substitute_quotes(
    text: str, quotes: dict[str, str]
) -> tuple[str, int]:
    """Replace `「X」` with `「<X translated>」` when X is a string the cache has an answer for.

    Card text quotes another card's skill or art name, and the model sometimes leaves the
    quote in Japanese while translating everything around it — so a card's rules say
    `「人生リセットボタン」` while the skill's own entry says `Tombol Reset Kehidupan`. The
    answer already exists; nothing was looking it up.

    **Exact matches only.** `quotes` is keyed on the whole quoted string, and a substring
    or fuzzy match here would rewrite a quotation into a different card's name — the
    failure mode #78 is a record of, arriving by a different route. A quoted string with
    no entry is left exactly as it is.

    Returns the rewritten text and the number of substitutions.
    """
    if not text or not quotes or QUOTE_OPEN not in text:
        return text, 0

    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        inner = match.group(1)
        translated = quotes.get(inner)
        # `translated == inner` is a decision, not a gap — a name that stays Japanese in
        # this locale. Substituting it would be a no-op that inflates the count.
        if not translated or translated == inner:
            return match.group(0)
        count += 1
        return f"{QUOTE_OPEN}{translated}{QUOTE_CLOSE}"

    pattern = re.compile(
        f"{re.escape(QUOTE_OPEN)}([^{re.escape(QUOTE_CLOSE)}]{{1,60}}){re.escape(QUOTE_CLOSE)}"
    )
    return pattern.sub(replace, text), count


#: Label a Q&A's quoted skill reports under.
CARD_WORDING_LABEL = "a skill quoted in a Q&A -> the name its card shows"

#: Label a rename reports under.
RENAME_LABEL = "a renamed character -> the glossary spelling"


def _cited_with_numbers(text: str) -> list[tuple[str | None, str]]:
    """Every `〈…〉` in `text` as `(card number before it, what it holds)`."""
    out = []
    for match in _CITED.finditer(text):
        number = _NUMBER_BEFORE.search(text, 0, match.start())
        out.append((number.group(1) if number else None, match.group(1)))
    return out


def _whose(
    source: str, value: str, names: dict[str, str], former: dict[str, str]
) -> list[str | None] | None:
    """Which renamed name each citation in `value` is, or None if that is not certain.

    Order proves nothing, because languages reorder. If the source cites one name only,
    every citation is that name. Otherwise a citation is identified by the card number in
    front of it, or by holding exactly a spelling the name is known by.
    """
    cited, found = _cited_with_numbers(source), _cited_with_numbers(value)
    if len(cited) != len(found):
        return None

    distinct = {name for _, name in cited}
    if len(distinct) == 1:
        return [next(iter(distinct))] * len(found)

    by_number = {number: name for number, name in cited if number}
    by_text = {
        spelling: name
        for name in distinct & names.keys()
        for spelling in (name, names[name], former.get(name))
        if spelling
    }
    owners = [by_number.get(number) or by_text.get(text) for number, text in found]
    for name in distinct & names.keys():
        if owners.count(name) != sum(cited_name == name for _, cited_name in cited):
            return None
    return owners


def rename(
    source: Any,
    value: Any,
    kind: str,
    names: dict[str, str],
    former: dict[str, str] | None = None,
) -> tuple[Any, int, bool]:
    """Give one cached translation the glossary spelling of the names its source cites.

    `names` maps the Japanese name to this locale's spelling, and `former` to the one its
    cards carried before. A `card_name` unit *is* the name, so it is replaced whole.
    Anywhere else only what stands inside `〈…〉` changes, and only when `_whose` is certain:
    a guess would put the wrong character in a card's rules. Never a plain text
    replacement: Spanish `pantera` is also a panther, in another character's art name.

    Returns the value, the number of names changed, and whether every citation of a renamed
    character was settled.
    """
    if kind == "card_name":
        spelling = names.get(source)
        if spelling is None or spelling == value:
            return value, 0, True
        return spelling, 1, True

    if isinstance(source, dict) and isinstance(value, dict):
        out, total, settled = dict(value), 0, True
        for name in PROSE_FIELDS:
            text, count, ok = rename(
                source.get(name), value.get(name), kind, names, former
            )
            if count:
                out[name] = text
            total += count
            settled = settled and ok
        return out, total, settled

    if not isinstance(source, str):
        return value, 0, True
    if not any(name in names for name in _CITED.findall(source)):
        return value, 0, True

    owners = _whose(source, value, names, former or {}) if isinstance(value, str) else None
    if owners is None:
        return value, 0, False

    count = 0
    remaining_owners = iter(owners)

    def respell(match: re.Match[str]) -> str:
        nonlocal count
        spelling = names.get(next(remaining_owners) or "")
        if spelling is None or spelling == match.group(1):
            return match.group(0)
        count += 1
        return f"〈{spelling}〉"

    return _CITED.sub(respell, value), count, True


def _normalise_value(
    value: Any, locale: str, quotes: dict[str, str] | None = None
) -> tuple[Any, dict[tuple[str, str], int]]:
    """Rewrite a cache value of either shape — a string, or a Q&A dict."""

    def one(text: str) -> tuple[str, dict[tuple[str, str], int]]:
        out, counts = normalise_text(text, locale)
        if quotes:
            out, n = substitute_quotes(out, quotes)
            if n:
                counts = {**counts, (QUOTE_LABEL, ""): n}
        return out, counts

    if isinstance(value, str):
        return one(value)

    if isinstance(value, dict):
        out = dict(value)
        totals: dict[tuple[str, str], int] = {}
        for name in PROSE_FIELDS:
            text = value.get(name)
            if not isinstance(text, str):
                continue
            out[name], counts = one(text)
            for wrong, right in QA_RULES.get(locale, ()):
                if found := out[name].count(wrong):
                    out[name] = out[name].replace(wrong, right)
                    counts = {**counts, (wrong, right): found}
            for rule, n in counts.items():
                totals[rule] = totals.get(rule, 0) + n
        return out, totals

    return value, {}


def _count(value: Any, needle: str) -> int:
    """Occurrences of `needle` across every prose string in a cache value."""
    if isinstance(value, str):
        return value.count(needle)
    if isinstance(value, dict):
        return sum(
            text.count(needle)
            for name in PROSE_FIELDS
            if isinstance(text := value.get(name), str)
        )
    return 0


def normalise_locale(
    entries: dict[str, Any],
    locale: str,
    quotes: dict[str, str] | None = None,
    *,
    names: dict[str, str] | None = None,
    former: dict[str, str] | None = None,
    sources: dict[str, Any] | None = None,
    wording: dict[str, str] | None = None,
) -> tuple[dict[str, Any], NormaliseReport]:
    """Rewrite every entry of one locale, returning the new values and a report.

    `names` is this locale's spelling of each `RENAMED` name, `former` what its cards say
    now, and `sources` the Japanese behind each cache key. Without `names` and `sources`
    the rename rule does not run. `wording` is what this locale's cards call each art, skill
    and keyword (`quoted_names.card_wording`); it needs `sources` too.

    Only changed entries appear in the returned mapping, so a caller can write exactly
    those back and leave every other entry's `source` and hash alone.

    Raises:
        ValueError: if a protected phrase's count changed. That is the failure this
            module is most at risk of — a rule that eats a character name — and it is
            checked rather than reasoned about, because the ordering that prevents it is
            easy to break with a well-meant new rule.
    """
    report = NormaliseReport(locale=locale)
    changed: dict[str, Any] = {}
    protected = PROTECTED.get(locale, ())
    before_counts = {phrase: 0 for phrase in protected}
    after_counts = {phrase: 0 for phrase in protected}

    for key, value in entries.items():
        for phrase in protected:
            before_counts[phrase] += _count(value, phrase)

        new_value, counts = _normalise_value(value, locale, quotes)
        if names and sources and key in sources:
            kind = key.split(":", 1)[0]
            new_value, renamed, settled = rename(
                sources[key], new_value, kind, names, former
            )
            if renamed:
                counts = {**counts, (RENAME_LABEL, ""): renamed}
            if not settled:
                report.unresolved.append(key)
        if wording and sources and key in sources:
            new_value, quoted, unpaired = quoted_names.use_card_wording(
                sources[key], new_value, wording, locale
            )
            if quoted:
                counts = {**counts, (CARD_WORDING_LABEL, ""): quoted}
            report.unpaired.extend((key, name) for name in unpaired)

        for phrase in protected:
            after_counts[phrase] += _count(new_value, phrase)

        if not counts:
            continue

        changed[key] = new_value
        report.entries_changed += 1
        for rule, n in counts.items():
            report.replacements[rule] = report.replacements.get(rule, 0) + n

        if len(report.examples) < 3 and isinstance(value, str):
            report.examples.append((value[:90], new_value[:90]))

    for phrase in protected:
        if before_counts[phrase] != after_counts[phrase]:
            raise ValueError(
                f"normalising {locale!r} changed the count of the protected phrase "
                f"{phrase!r}: {before_counts[phrase]} -> {after_counts[phrase]}. "
                "A rule is eating a name it must not touch."
            )

    return changed, report


def remaining(entries: dict[str, Any], locale: str) -> dict[str, int]:
    """Variants still present after a pass — the check that it actually finished.

    A pass that reports replacements but leaves variants behind has produced a fifth
    spelling rather than removing four, which is the specific way an ordered rewrite goes
    wrong.

    Covers the global patterns as well as the locale's literal rules. It has to: a regex
    that half-applies leaves exactly the same kind of residue, and a check that silently
    ignores a whole rule kind reports `✓` for a pass that did not finish.

    Quote substitution is deliberately **not** checked here. A `「…」` with no cache answer
    is a normal, permanent state — most quoted strings are flavour prose, not names — so
    counting them would report failure on every run for something that is not a defect.
    """
    rules = RULES.get(locale, ())
    protected = PROTECTED.get(locale, ())
    counts: dict[str, int] = {}

    for value in entries.values():
        texts: list[str] = []
        if isinstance(value, str):
            texts = [value]
        elif isinstance(value, dict):
            texts = [
                text
                for name in PROSE_FIELDS
                if isinstance(text := value.get(name), str)
            ]

        for text in texts:
            for phrase in protected:
                text = text.replace(phrase, "")
            for wrong, _ in rules:
                found = len(re.findall(re.escape(wrong), text))
                if found:
                    counts[wrong] = counts.get(wrong, 0) + found
            for pattern, _, label in GLOBAL_PATTERNS:
                found = len(pattern.findall(text))
                if found:
                    counts[label] = counts.get(label, 0) + found

    return counts
