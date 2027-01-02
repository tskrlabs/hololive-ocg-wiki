"""Batching translatable units into API calls.

Replaces v1's one-card-per-call loop. The old code sent one card per request **per
locale**, so a cold full run was 2,463 × 6 = **14,778 calls**. Batching distinct units by
kind brings that to roughly 600, because the distinct-unit corpus is 284 KB against 1.42
MB of whole-card text and each string is sent once rather than once per card printing it.

## Why batches are per kind

A batch shares one prompt, and the prompt is per kind (see `prompts_v2`). Mixing an art
name and an effect into one call means one instruction has to cover both, which is the
compromise the old whole-card prompt made.

## Why a character budget rather than a unit count

Units are wildly uneven: a tag is 4 characters and a Q&A entry averages 297. A fixed count
would send 50 tags in one tiny call and 50 Q&A entries in one that risks the reply limit.
Packing to a character budget makes every call roughly the same size.

## Failure is per batch, not per run

A batch whose reply is unparseable, or whose units come back with lost mask tokens, is
reported and skipped — the other batches still land. A partial run is fine because the
cache is the unit of progress: whatever succeeded is cached, and a re-run sends only what
is still stale. That is the same property ADR 0002 established, now at unit granularity.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Iterable

from .masking import (
    MASKABLE_FIELDS,
    MaskError,
    Masked,
    mask,
    mask_fields,
    unmask,
    unmask_fields,
)
from .prompts_v2 import build_prompt, is_prose
from .units import Unit

# Characters of source text per call. Chosen so a batch's *reply* stays well inside a
# single response: the largest kind (Q&A) averages ~297 chars per unit, so 4,000 is ~13
# Q&A entries or ~400 tags. Larger batches are cheaper per unit but lose more work when
# one reply is malformed.
DEFAULT_CHAR_BUDGET = 4000


@dataclass
class BatchItem:
    """One unit inside a batch, with its masked form.

    `masked` covers a string unit; `field_masks` covers a structured one. Exactly one is
    populated — they are the same mechanism applied to the two shapes a `Unit.value` can
    take, kept as separate fields because restoring them differs (one string against a
    named set of them).
    """

    unit: Unit
    masked: Masked
    #: Masked prose fields, for a dict-valued unit. `{field name -> Masked}`.
    field_masks: dict[str, Masked] = field(default_factory=dict)
    #: The unit's value with those fields masked — what the model is actually sent.
    masked_value: object | None = None

    @property
    def context(self) -> dict[str, str]:
        return self.unit.context.as_dict()

    def fingerprint(self, locale: str) -> str:
        """Short id for this text, in this locale, with these names behind its tokens."""
        names = self.masked.tokens or {
            token: key
            for masked in self.field_masks.values()
            for token, key in masked.tokens.items()
        }
        content = json.dumps([locale, self.unit.key, names], sort_keys=True)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:8]


@dataclass
class Batch:
    """One API call: units of a single kind, for a single locale."""

    kind: str
    locale: str
    items: list[BatchItem] = field(default_factory=list)
    #: `(Japanese, wording to use)` pairs for the prompt. See `terms.TermList.pairs`.
    terms: list[tuple[str, str]] = field(default_factory=list)
    #: Ids that say which text they belong to. See `id_of`.
    traceable_ids: bool = False

    @property
    def size(self) -> int:
        return len(self.items)

    @property
    def char_count(self) -> int:
        return sum(item.unit.char_count for item in self.items)

    @property
    def has_context(self) -> bool:
        return any(item.context for item in self.items)

    def id_of(self, index: int) -> str:
        """The id of one item, in the payload and in the reply.

        Positional by default: an API reply answers the request it came from, and a
        64-character key repeated 40 times is pure token cost.

        A reply that arrives as a *file* has no such tie. Every batch has an item `0`, so
        two swapped files would both parse and put every text on the wrong card. With
        `traceable_ids` the id also carries a fingerprint of its text, and a reply from
        another batch simply does not match.
        """
        if not self.traceable_ids:
            return str(index)
        return f"{index}-{self.items[index].fingerprint(self.locale)}"

    @property
    def ids(self) -> list[str]:
        return [self.id_of(index) for index in range(self.size)]

    def payload(self) -> str:
        """The JSON the model receives: `{id: text}`, or `{id: {text, context}}`."""
        entries: dict[str, object] = {}
        for index, item in enumerate(self.items):
            if isinstance(item.unit.value, str):
                value: object = item.masked.text
            else:
                # The masked dict, so a Q&A question reaches the model with `[[N3]]`
                # where a card name was. Falls back to the raw value for a structured
                # unit that carried no maskable field.
                value = (
                    item.masked_value
                    if item.masked_value is not None
                    else item.unit.value
                )
            if item.context and is_prose(self.kind):
                entries[self.id_of(index)] = {"text": value, "context": item.context}
            else:
                entries[self.id_of(index)] = value
        return json.dumps(entries, ensure_ascii=False, indent=2)

    def prompt(self) -> str:
        return build_prompt(
            kind=self.kind,
            locale=self.locale,
            payload=self.payload(),
            with_context=self.has_context and is_prose(self.kind),
            terms=self.terms,
        )


@dataclass
class BatchResult:
    """What came back from one batch."""

    batch: Batch
    translations: dict[str, object] = field(default_factory=dict)
    """unit key -> translated value, for units that came back intact."""
    rejected: dict[str, str] = field(default_factory=dict)
    """unit key -> why its reply was not accepted."""

    @property
    def failures(self) -> list[str]:
        return [f"{key}: {reason}" for key, reason in self.rejected.items()]

    @property
    def ok(self) -> int:
        return len(self.translations)


def build_batches(
    units: Iterable[Unit],
    locale: str,
    table: list[tuple[str, str]],
    char_budget: int = DEFAULT_CHAR_BUDGET,
    *,
    terms: list[tuple[str, str]] | None = None,
    traceable_ids: bool = False,
) -> list[Batch]:
    """Group units into per-kind batches, masking each on the way in.

    Units are sorted within a kind by their content address, so batch composition is
    deterministic — a re-run after a partial failure sends the same groupings, which
    makes "batch 7 failed" a reproducible statement rather than a coincidence of dict
    ordering.
    """
    by_kind: dict[str, list[Unit]] = {}
    for unit in units:
        by_kind.setdefault(unit.kind, []).append(unit)

    def new_batch(kind: str) -> Batch:
        return Batch(
            kind=kind, locale=locale, terms=terms or [], traceable_ids=traceable_ids
        )

    batches: list[Batch] = []
    for kind in sorted(by_kind):
        current = new_batch(kind)
        for unit in sorted(by_kind[kind], key=lambda u: u.key):
            # Both shapes are masked. A string is masked whole; a dict has its prose
            # fields masked and everything else passed through (`MASKABLE_FIELDS`).
            #
            # The dict half was missing until #28: this masked strings only, so Q&A —
            # the field where card names appear *most*, because a ruling cites the card
            # it is about — reached the model with its names unprotected. 863 Japanese
            # names survived in English Q&A alone, 132 of 133 of which had a curated
            # translation waiting in the glossary.
            masked = Masked(text="", original="")
            field_masks: dict[str, Masked] = {}
            masked_value: object | None = None

            if isinstance(unit.value, str):
                masked = mask(unit.value, table)
            elif isinstance(unit.value, dict):
                masked_value, field_masks = mask_fields(unit.value, table)

            if current.items and current.char_count + unit.char_count > char_budget:
                batches.append(current)
                current = new_batch(kind)
            current.items.append(
                BatchItem(
                    unit=unit,
                    masked=masked,
                    field_masks=field_masks,
                    masked_value=masked_value,
                )
            )
        if current.items:
            batches.append(current)

    return batches


def _no_repeats(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """`json.loads` keeps the last of two equal keys, silently dropping a translation."""
    out = dict(pairs)
    if len(out) != len(pairs):
        names = [name for name, _ in pairs]
        repeated = sorted({name for name in names if names.count(name) > 1})
        raise ValueError(f"the reply uses {', '.join(repeated)} more than once")
    return out


def parse_reply(text: str) -> dict[str, object]:
    """Pull the JSON object out of a model reply.

    Models sometimes wrap JSON in prose or a fence despite being told not to, so this
    takes everything between the first `{` and the last `}` — v1's approach, kept because
    it has worked against this endpoint for a year.
    """
    start = text.find("{")
    end = text.rfind("}") + 1
    if start == -1 or end == 0:
        raise ValueError("no JSON object found in the reply")
    return json.loads(text[start:end], object_pairs_hook=_no_repeats)


def _structure_problem(source: dict, raw: dict) -> str | None:
    """Why a structured reply (Q&A) cannot be used, or None.

    Every source field must come back. Masking only guards the fields it actually replaced
    a name in, so a reply that renamed or dropped fields passed through untouched:
    `unmask_fields` skips anything unmasked, and a unit with no maskable prose skips it
    entirely. Six `{"text": …}` replies reached the cache that way on the 2,835-card run
    and surfaced only at `build`, as `Extra inputs are not permitted`, after the run had
    paid for them. A field lost here is the same defect as a lost placeholder, and it gets
    the same verdict: drop the unit, leave it stale, retry next run.

    `related_cards` is source data the site builds links from, never text.
    """
    if missing := source.keys() - raw.keys():
        return f"reply is missing {', '.join(sorted(missing))}"
    if extra := raw.keys() - source.keys():
        return f"reply has unexpected {', '.join(sorted(extra))}"
    if raw.get("related_cards") != source.get("related_cards"):
        return "reply changed related_cards, which is not text"
    for name in MASKABLE_FIELDS:
        if source.get(name) and not isinstance(raw.get(name), str):
            return f"expected a string in {name}, got {type(raw.get(name)).__name__}"
        if source.get(name) and not raw[name].strip():
            return f"{name} came back empty"
    return None


def collect_result(
    batch: Batch, reply: dict[str, object], restorer: object
) -> BatchResult:
    """Match a reply back to its units, unmasking and validating each.

    A unit whose mask tokens did not survive is **dropped, not stored**. It stays stale
    and is retried on the next run, which is strictly better than caching a name-mangled
    string that would then need a human to notice it.
    """
    result = BatchResult(batch=batch)

    for index, item in enumerate(batch.items):
        key, source = item.unit.key, item.unit.value
        raw = reply.get(batch.id_of(index))
        if raw is None:
            result.rejected[key] = "missing from the reply"
            continue

        expected = str if isinstance(source, str) else dict
        if not isinstance(raw, expected):
            wanted = "a string" if expected is str else "an object"
            result.rejected[key] = f"expected {wanted}, got {type(raw).__name__}"
            continue

        try:
            if isinstance(raw, str):
                if not raw.strip():
                    result.rejected[key] = "came back empty"
                    continue
                result.translations[key] = unmask(
                    raw, item.masked, restorer, batch.locale
                )
            else:
                # A structured unit: restore its masked prose fields and pass the rest
                # through.
                if problem := _structure_problem(source, raw):
                    result.rejected[key] = problem
                    continue
                result.translations[key] = unmask_fields(
                    raw, item.field_masks, restorer, batch.locale
                )
        except MaskError as exc:
            result.rejected[key] = str(exc).splitlines()[0]

    return result


@dataclass
class BatchPlan:
    """What a run would send, for `--dry-run`."""

    batches: list[Batch]

    @property
    def call_count(self) -> int:
        return len(self.batches)

    @property
    def unit_count(self) -> int:
        return sum(batch.size for batch in self.batches)

    @property
    def char_count(self) -> int:
        return sum(batch.char_count for batch in self.batches)

    def by_kind(self) -> dict[str, tuple[int, int, int]]:
        """kind -> (batches, units, chars)"""
        out: dict[str, tuple[int, int, int]] = {}
        for batch in self.batches:
            calls, units, chars = out.get(batch.kind, (0, 0, 0))
            out[batch.kind] = (calls + 1, units + batch.size, chars + batch.char_count)
        return out

    def lines(self) -> list[str]:
        out = []
        for kind, (calls, units, chars) in sorted(self.by_kind().items()):
            out.append(f"  {kind:15s} {calls:3d} calls  {units:5d} units  {chars:7,d} chars")
        return out
