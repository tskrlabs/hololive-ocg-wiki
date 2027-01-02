"""A Q&A that quotes an art, skill or keyword uses the name its card shows (#81).

A ruling cites a card's skill in `「…」`, and the model translates that name afresh each
time: `「雨乞い」` is "Memanggil Hujan" on the Indonesian card and came back as "Amagoi" in
the ruling about it. Both are fair translations, and a reader holding the card cannot tell
they are the same skill. The card's own wording is already in the cache, so this is a
lookup and not a translation.

`normalise.substitute_quotes` covers only a name left in *Japanese*. Here the quote is
already translated, so nothing in it says which Japanese name it was. That has to come from
the source, by pairing the quotes of the two texts.

**Position does not prove a pair.** Languages reorder, and not only whole cards: English
moves `アーツ「新月」の「アーツダメージ」` to `the "Arts damage" of the Art "New Moon"`, where
both quotes belong to one card. So every possible pairing is scored: how like the card's
wording a quote already is, whether its numbers agree, and which card number stands beside
it. Only a clear winner is used. Anything else is left alone and reported, because a wrong
pair would put another card's skill into a ruling, which is worse than an unfamiliar
translation.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from itertools import permutations
from typing import Any, Iterable, Mapping

from .units import Unit

#: The unit kinds a Q&A quotes by name.
NAME_KINDS = ("art_name", "keyword_name", "skill_name")

#: Locales whose Q&A has been reviewed under this rule. Thai is left out because nobody has
#: read what it would change there, not because the rule cannot handle it.
LOCALES = ("tc", "id", "es", "en", "ko")

#: How much a quotation standing in the same place counts towards a pair. Chinese and Korean
#: keep the Japanese order; the others move a clause freely, so there it only breaks a tie.
_SAME_PLACE = {"tc": 0.25, "ko": 0.25}
_SAME_PLACE_ELSEWHERE = 0.05

PROSE_FIELDS = ("question", "answer")

#: Opening mark -> the closing ones it is found with, the right one first. The Spanish run
#: closed eight of its `«` with the source's `」`.
_PAIRS = {"「": "」", "『": "』", "“": "”", "«": "»」"}
_NUMBER = re.compile(r"h[A-Z]+\d*-\d+")
_KANA = re.compile(r"[ぁ-ゖァ-ヺー]")
_JAPANESE = re.compile(r"[ぁ-ゖァ-ヺー一-鿿]")
_HANGUL = re.compile(r"[가-힣]")

#: How far the best pairing has to beat the next one to be believed.
_MARGIN = 0.2
#: Past this many quotations in one text there are too many pairings to try.
_MOST_QUOTES = 7

#: Korean particles that depend on whether the word before them ends in a consonant, as
#: `(after a consonant, after a vowel)`. Longest first, so `으로` is not read as `로`.
_PARTICLES = (("으로", "로"), ("이라", "라"), ("이나", "나"), ("을", "를"), ("은", "는"), ("과", "와"), ("이", "가"))


def _loose(name: str) -> str:
    """`name` without the width, dash and punctuation the official Q&A varies freely.

    It writes `オリ－を見てください！` for `オリーを見てください！`, and `?` for `？`.
    """
    return re.sub(r"[\W_ー]+", "", unicodedata.normalize("NFKC", name))


def card_wording(units: Iterable[Unit], translated: Mapping[str, Any]) -> dict[str, str]:
    """Japanese name -> what this locale's cards call it, for every name a card prints.

    `translated` maps a unit key to its translation. A name with two different answers is
    left out: there would be no telling which card's the quote means.
    """
    found: dict[str, set[str]] = {}
    for unit in units:
        value = translated.get(unit.key)
        if unit.kind in NAME_KINDS and isinstance(value, str) and value:
            for name in {unit.value, _loose(unit.value)} - {""}:
                found.setdefault(name, set()).add(value)
    return {name: next(iter(values)) for name, values in found.items() if len(values) == 1}


def _quotes(text: str) -> list[tuple[int, int]]:
    """`(start, end)` of what each outermost quotation holds, without its marks."""
    spans = []
    position = 0
    while position < len(text):
        mark = text[position]
        end = -1
        if mark == '"':
            end = text.find('"', position + 1)
        elif mark in _PAIRS:
            depth = 1
            for index in range(position + 1, len(text)):
                depth += (text[index] == mark) - (text[index] in _PAIRS[mark])
                if depth == 0:
                    end = index
                    break
        if end > 0:
            spans.append((position + 1, end))
            position = end
        position += 1
    return spans


def _cards_beside(text: str, spans: list[tuple[int, int]]) -> list[str | None]:
    """The card number nearest each quotation, on either side of it."""
    numbers = [(m.start(), m.end(), m.group()) for m in _NUMBER.finditer(text)]
    return [
        min(((max(start - e, s - end), number) for s, e, number in numbers), default=(0, None))[1]
        for start, end in spans
    ]


def _alike(card: str, quoted: str) -> float:
    return SequenceMatcher(None, _loose(card).lower(), _loose(quoted).lower()).ratio()


def _is_settled(name: str, quoted: str, known: dict[str, str]) -> bool:
    """`quoted` is the Japanese itself, or what the other half of this Q&A called `name`."""
    return bool(_loose(quoted)) and _loose(quoted) in (_loose(name), known.get(name))


def _likeness(name: str, card: str | None, quoted: str, known: dict[str, str]) -> float:
    """How plausible it is that `quoted` translates the source quotation `name`."""
    if _is_settled(name, quoted, known):
        return 1.0
    if card:
        alike = _alike(card, quoted)
    else:
        # Rules text or a number. Its digits survive translation, and little else does.
        ours, theirs = (
            sorted(re.findall(r"\d+", unicodedata.normalize("NFKC", text))) for text in (name, quoted)
        )
        if ours != theirs:
            return 0.0
        alike = 0.8 if ours else 0.3
    # A sentence of rules does not become two words, nor a name a sentence. Japanese takes
    # fewer characters to say the same thing than an alphabet does.
    expected = len(name) * (1 if _JAPANESE.search(quoted) or _HANGUL.search(quoted) else 2.5)
    return alike + 0.3 * min(expected, len(quoted)) / max(expected, len(quoted), 1)


def _pair(
    source: str, text: str, cards: dict[int, str], locale: str, known: dict[str, str]
) -> list[int | None] | None:
    """Which source quotation each quotation in `text` is, or None if that is not certain.

    None for the whole text when no pairing stands out, and for a single quotation when the
    rest is clear but that one is not.

    `cards` is the card's wording for the source quotations that are names, by index, and
    `known` what the other half of the same Q&A was found to call a name.
    """
    ours, theirs = _quotes(source), _quotes(text)
    if len(ours) != len(theirs) or len(ours) > _MOST_QUOTES:
        return None
    names = [source[start:end] for start, end in ours]
    if len(set(names)) <= 1:
        return list(range(len(theirs)))

    # Japanese puts the card before its skill; a translation may put it on either side.
    owners = [(_NUMBER.findall(source, 0, start) or [None])[-1] for start, _ in ours]
    beside = _cards_beside(text, theirs)
    same_place = _SAME_PLACE.get(locale, _SAME_PLACE_ELSEWHERE)
    score = [
        [
            _likeness(names[i], cards.get(i), text[start:end], known)
            + 0.3 * (owners[i] is not None and owners[i] == beside[j])
            + same_place * (i == j)
            for i in range(len(ours))
        ]
        for j, (start, end) in enumerate(theirs)
    ]
    # Keyed on the names, since swapping two quotations of one name changes nothing.
    best: dict[tuple[str, ...], tuple[float, tuple[int, ...]]] = {}
    for order in permutations(range(len(ours))):
        total = sum(score[j][i] for j, i in enumerate(order))
        key = tuple(names[i] for i in order)
        if key not in best or total > best[key][0]:
            best[key] = (total, order)
    ranked = sorted(best.values(), reverse=True)
    if ranked[0][0] - ranked[1][0] < _MARGIN:
        return None

    order = ranked[0][1]
    if locale in _SAME_PLACE:
        return list(order)

    # Where clauses move, a name can lose its place to a phrase of rules text beside it. If
    # one name is not recognisable, the length and position that placed it are not enough,
    # and then only what is plainly itself can be trusted around it.
    def recognised(j: int, i: int, enough: float) -> bool:
        quoted = text[slice(*theirs[j])]
        return _is_settled(names[i], quoted, known) or _alike(cards[i], quoted) >= enough

    phrase = any(i not in cards and not re.search(r"\d", names[i]) for i in order)
    if phrase and not all(recognised(j, i, 0.3) for j, i in enumerate(order) if i in cards):
        return [i if i in cards and recognised(j, i, 0.6) else None for j, i in enumerate(order)]
    return list(order)


def _settled_pairs(source: str, text: str, known: dict[str, str]) -> list[int | None]:
    """The pairs that need no pairing: a quotation that is a name's settled old wording."""
    names = [source[start:end] for start, end in _quotes(source)]
    return [
        next((i for i, name in enumerate(names) if _is_settled(name, text[start:end], known)), None)
        for start, end in _quotes(text)
    ]


def _render(name: str, old: str, source: str, mark: str) -> str:
    """The card's wording as it goes inside these quotation marks."""
    if mark == '"':
        name = name.replace('"', "'")
    # American style puts the sentence's own comma or full stop inside the quotation.
    if old[-1:] in (",", ".") and source[-1:] not in (".", "…", "。") and name[-1:] not in ("!", "?", "~", ".", ","):
        name += old[-1]
    return name


def _with_particle(name: str, rest: str) -> str:
    """`rest`, opening with the Korean particle that agrees with `name`."""
    spoken = re.sub(r"[\W_]+$", "", name)
    if not spoken or not "가" <= spoken[-1] <= "힣":
        return rest
    final = (ord(spoken[-1]) - ord("가")) % 28
    for closed, opened in _PARTICLES:
        match = re.match(rf"({closed}|{opened})(?=[\s,.?!]|$|는|고)", rest)
        if match:
            # `로` also follows a final ㄹ, which is number 8.
            takes_closed = final != 0 and not (closed == "으로" and final == 8)
            return (closed if takes_closed else opened) + rest[match.end():]
    return rest


def _apply_text(
    source: str, text: str, wording: dict[str, str], locale: str, known: dict[str, str]
) -> tuple[str, int, list[str]]:
    """Rewrite one half of a Q&A, adding to `known` what each name was called before."""
    wanted = {}
    for index, (start, end) in enumerate(_quotes(source)):
        name = source[start:end]
        card = wording.get(name) or wording.get(_loose(name))
        if card:
            wanted[index] = (name, card)
    if not wanted:
        return text, 0, []

    pairs = _pair(source, text, {index: card for index, (_, card) in wanted.items()}, locale, known)
    if pairs is None:
        pairs = _settled_pairs(source, text, known)

    count = 0
    paired = {wanted[index][0] for index in pairs if index in wanted}
    left = [name for name, card in wanted.values() if name not in paired and card not in text]
    for (start, end), index in reversed(list(zip(_quotes(text), pairs))):
        if index is None or index not in wanted:
            continue
        name, card = wanted[index]
        old = text[start:end]
        known[name] = _loose(old)
        new = _render(card, old, name, text[start - 1])
        mark = text[start - 1]
        close = _PAIRS.get(mark, mark)[0]
        if new == old and text[end] == close:
            continue
        # Chinese shares its characters with Japanese, so there only kana says "untranslated".
        japanese = _KANA if locale == "tc" else _JAPANESE
        if japanese.search(card) and not japanese.search(old):
            # The card itself is still in Japanese. Copying that would be a step back.
            left.append(name)
            continue
        rest = text[end + 1:]
        if locale == "ko":
            rest = _with_particle(new, rest)
        text = text[:start] + new + close + rest
        count += 1
    return text, count, left


def use_card_wording(
    source: Any, value: Any, wording: dict[str, str], locale: str
) -> tuple[Any, int, list[str]]:
    """Give one cached Q&A the names its cards show.

    Returns the value, how many names changed, and the Japanese names it could not settle.
    """
    if locale not in LOCALES or not isinstance(source, dict) or not isinstance(value, dict):
        return value, 0, []

    out, total = dict(value), 0
    left: dict[str, list[str]] = {}
    known: dict[str, str] = {}
    # The question again at the end: the answer may have settled a name it could not, and a
    # ruling that calls one skill two things is worse than one that calls it the wrong thing.
    for field in (*PROSE_FIELDS, PROSE_FIELDS[0]):
        if isinstance(source.get(field), str) and isinstance(out.get(field), str):
            out[field], count, left[field] = _apply_text(
                source[field], out[field], wording, locale, known
            )
            total += count
    return out, total, [name for names in left.values() for name in names]
