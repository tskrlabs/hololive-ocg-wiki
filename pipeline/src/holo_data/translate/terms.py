"""The term list: one wording per game term and locale, for new translations.

**Why it exists.** Masking settles names, but nothing settled the game's own vocabulary, so
live text says `牌庫`, `牌組` and `牌堆` for one word. A model left to choose is consistent
with itself and not with the cards already on the site. `glossary/terms.json` names the
wording to use: for each term, the one on the most card pages when it was counted
(ADR 0016). Every prompt carries the list for its language.

**A prompt can be ignored**, so `check` looks at the result. It reports and nothing more: it
never rejects a reply, changes text or fails a build, because a term can be left out for
good reason ("draw 1 card" has no "deck") and only a reader can tell.

## The file

Each term has the Japanese to show (`source`), a regex that finds it (`match`), and
`inside`: longer terms that contain it, whose wordings are set aside first so that `應援牌庫`
is not also counted as `牌庫`. `not_in` lists kinds of text the check skips for this term:
in a Q&A the asker says "my", so 自分の is rightly not "your" there. Per locale:

- `use`: what the prompt says.
- `wordings`: the known ones, **in matching order**, with the pages that print each. A longer
  wording must come before one it contains (`Collaboration` before `Collab`), because each
  is removed from the text before the next is tried. One is `listed`. A `weak` one is also
  an ordinary word, so it is tried only when nothing else matched.
- `tie`: the two top wordings are within about 5%, so the maintainer chose.
- `note`: who or what decided, where it was not simply the wording with the most pages.

`pages` is a record of how the choice was made, not a live figure. Nothing recounts it. It
counts `text` exactly as written, ignoring capitals: `推し技能` and `推技能` are two wordings,
and adding them up once put the rarer one in this list. Counted together are only the forms of
one word (`derribado`, `derribada`), what fills the X in `Solo posición X`, and some rare
unlisted variants that share one entry (`El / Eru / Elmu`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .. import glossary
from .masking import MASKABLE_FIELDS, mask, mask_fields
from .units import Unit

#: Titles, not rules text: puns and names, where a fixed vocabulary does not apply.
UNCHECKED_KINDS = frozenset({"card_name", "tag", "art_name", "keyword_name", "skill_name", "set_name"})

# Stands in for removed text, so that what was on either side does not join up.
_GAP = " ◦ "

_CITED_CARD = re.compile(r"〈[^〈〉]*〉")
_QUOTED_SOURCE = re.compile(r"「([^「」]*)」")
# Every way a translation has written the source's 「…」. Bounded, so that one stray quote
# mark cannot hide a sentence from the check.
_QUOTED = re.compile(
    r"「[^「」\n]{1,80}」|『[^『』\n]{1,80}』|“[^“”\n]{1,80}”|‘[^‘’\n]{1,80}’"
    r"|«[^«»\n]{1,80}»|\"[^\"\n]{1,80}\""
)


class TermListError(RuntimeError):
    """The committed term list is missing or malformed."""


@dataclass(frozen=True)
class Wording:
    text: str
    pattern: re.Pattern[str]
    pages: int = 0
    listed: bool = False
    weak: bool = False


@dataclass(frozen=True)
class Choice:
    """One term in one locale."""

    use: str
    wordings: tuple[Wording, ...]
    tie: bool = False
    note: str | None = None

    def split(self, text: str) -> tuple[list[Wording], str]:
        """The wordings found in `text`, and `text` without them."""
        found: list[Wording] = []
        for wording in self.wordings:
            if wording.weak and found:
                continue
            text, count = wording.pattern.subn(_GAP, text)
            if count:
                found.append(wording)
        return found, text


@dataclass(frozen=True)
class Term:
    id: str
    source: str
    pattern: re.Pattern[str]
    inside: tuple[str, ...]
    choices: dict[str, Choice]
    not_in: tuple[str, ...] = ()


@dataclass(frozen=True)
class Finding:
    """One term in one translation that does not read as the list says."""

    locale: str
    key: str
    term: Term
    #: Unlisted wordings that were used. Empty when no known wording was found at all:
    #: the term was left out, or written in a way the list does not know.
    used: tuple[str, ...]


@dataclass(frozen=True)
class TermList:
    terms: tuple[Term, ...]

    @classmethod
    def load(cls, directory: Path | None = None) -> "TermList":
        path = (directory or glossary.GLOSSARY_DIR) / "terms.json"
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise TermListError(f"no term list at {path}") from None
        return cls.from_json(raw)

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> "TermList":
        terms = []
        for entry in raw["terms"]:
            choices = {}
            for locale, choice in entry["locales"].items():
                wordings = tuple(
                    Wording(
                        text=w["text"],
                        pattern=re.compile(
                            w.get("match") or re.escape(w["text"]), re.IGNORECASE
                        ),
                        pages=w.get("pages", 0),
                        listed=w.get("listed", False),
                        weak=w.get("weak", False),
                    )
                    for w in choice["wordings"]
                )
                if sum(w.listed for w in wordings) != 1:
                    raise TermListError(
                        f"{entry['id']}/{locale}: exactly one wording must be listed"
                    )
                choices[locale] = Choice(
                    use=choice["use"],
                    wordings=wordings,
                    tie=choice.get("tie", False),
                    note=choice.get("note"),
                )
            terms.append(
                Term(
                    id=entry["id"],
                    source=entry["source"],
                    pattern=re.compile(entry["match"]),
                    inside=tuple(entry.get("inside", ())),
                    not_in=tuple(entry.get("not_in", ())),
                    choices=choices,
                )
            )
        ids = {term.id for term in terms}
        if len(ids) != len(terms):
            raise TermListError("a term id appears twice")
        if unknown := {i for term in terms for i in term.inside} - ids:
            raise TermListError(f"`inside` names unknown terms: {sorted(unknown)}")
        return cls(terms=tuple(terms))

    def pairs(self, locale: str) -> list[tuple[str, str]]:
        """`(Japanese, wording to use)`: everything a prompt is given."""
        return [
            (term.source, term.choices[locale].use)
            for term in self.terms
            if locale in term.choices
        ]

    def check(
        self,
        unit: Unit,
        value: Any,
        locale: str,
        table: Iterable[tuple[str, str]],
        restorer: Any,
        quotes: dict[str, str] | None = None,
    ) -> list[Finding]:
        """Where one translation departs from the list. Changes nothing.

        Official names, card names in 〈 〉 and quoted skill names are left out on both
        sides: a name may contain a term, and it is not ours to reword. `quotes` maps a
        Japanese title to its translation in this locale, which also finds a quoted name
        whose quote marks were lost.
        """
        if unit.kind in UNCHECKED_KINDS:
            return []

        source, text = _comparable(unit, value, locale, list(table), restorer, quotes or {})
        by_id = {term.id: term for term in self.terms}
        findings = []
        for term in self.terms:
            choice = term.choices.get(locale)
            if choice is None or unit.kind in term.not_in:
                continue
            if not term.pattern.search(source):
                continue

            remaining = text
            for longer in (by_id[i] for i in term.inside):
                if locale in longer.choices and longer.pattern.search(source):
                    _, remaining = longer.choices[locale].split(remaining)

            found, _ = choice.split(remaining)
            used = tuple(w.text for w in found if not w.listed)
            if used or not found:
                findings.append(Finding(locale, unit.key, term, used))
        return findings


def _prose(value: Any) -> str:
    if isinstance(value, str):
        return value
    return "\n".join(str(value.get(name) or "") for name in MASKABLE_FIELDS)


def _comparable(
    unit: Unit,
    value: Any,
    locale: str,
    table: list[tuple[str, str]],
    restorer: Any,
    quotes: dict[str, str],
) -> tuple[str, str]:
    """Source and translation with every name taken out of both."""
    if isinstance(unit.value, str):
        masks = [mask(unit.value, table)]
    else:
        masks = list(mask_fields(unit.value, table)[1].values())

    source = "\n".join(masked.text for masked in masks)
    text = _prose(value)

    quoted = _QUOTED_SOURCE.findall(_prose(unit.value))
    names = {quotes[name] for name in quoted if quotes.get(name)}
    names |= {
        restorer.display(key, locale, surface=masked.surfaces[token])
        for masked in masks
        for token, key in masked.tokens.items()
    }

    text = _CITED_CARD.sub(_GAP, text)
    # Longest first, for the reason `mask_table` sorts: names nest.
    for name in sorted(names, key=len, reverse=True):
        text = text.replace(name, _GAP)
    if quoted:
        text = _QUOTED.sub(_GAP, text)

    return _QUOTED_SOURCE.sub(_GAP, _CITED_CARD.sub(_GAP, source)), text
