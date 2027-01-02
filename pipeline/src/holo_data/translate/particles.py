"""Korean particles that depend on how the word before them ends.

`을` follows a consonant and `를` a vowel, and so on for a handful more. A name is a
placeholder while its sentence is translated, so whoever translates cannot know which one
fits: a careful one writes both, `[[N0]]을(를)`, and the others guess and are wrong about
four times in ten. The pipeline knows the name, so it chooses when it puts the name back
(`masking.unmask`). `quoted_names` uses the same rule when it changes a quoted skill.

**Only text being written is touched.** Nothing here runs over existing translations.

An unknown ending is left as it is. The `24` of `믹코로네24` may be read three ways, and
`을(를)` is clumsy where a wrong particle is wrong.
"""

from __future__ import annotations

import re

_END = r"[\s,.?!:;)…]|$"

#: `(after a consonant, after a vowel, what may follow)`. Longest first, so that `으로` is not
#: read as `로`. What follows is what tells a particle from the start of another word, and it
#: differs: `이고` is the verb "is", and must not become `가고`.
_PARTICLES = (
    ("으로", "로", rf"{_END}|도|는|만|서|써|부터|의"),
    ("이라", "라", rf"{_END}|는|고|면|도|서"),
    ("이나", "나", _END),
    ("을", "를", _END),
    ("은", "는", _END),
    ("과", "와", rf"{_END}|의|는|도|만"),
    ("이", "가", _END),
)
_ONE_FORM = tuple(
    (closed, opened, re.compile(rf"(?:{closed}|{opened})(?={after})"))
    for closed, opened, after in _PARTICLES
)


def _both(closed: str, opened: str) -> re.Pattern[str]:
    forms = [f"{closed}({opened})", f"{opened}({closed})", f"{closed}/{opened}", f"{opened}/{closed}"]
    if closed.endswith(opened):  # 으로 and 로: written (으)로
        forms.append(f"({closed[: -len(opened)]}){opened}")
    return re.compile("|".join(re.escape(form) for form in forms))


_BOTH_FORMS = tuple((closed, opened, _both(closed, opened)) for closed, opened, _ in _PARTICLES)

#: `(이)` before any other ending: (이)고, (이)면, (이)어야. After a vowel it is dropped, and
#: what follows may contract with it.
_COPULA = re.compile(r"\(이\)(?=[가-힣])")
_CONTRACTED = {"어": "여", "었": "였", "에": "예"}

#: How names in Latin letters or digits are read, by their last word. Only what official
#: names and tags end in, and only where every reading in use ends the same way: `holoX` is
#: 홀로엑스 or 홀록스, a vowel in both. `miComet`, `Riscot` and `24` are left out for that reason.
READINGS = {
    "35P": "피",
    "AZKi": "아즈키",
    "Advent": "어드벤트",
    "DEV_IS": "데바이스",
    "EN": "이엔",
    "FUWAMOCO": "후와모코",
    "GLOW": "글로우",
    "ID": "아이디",
    "IRyS": "아이리스",
    "JP": "제이피",
    "Justice": "저스티스",
    "KFP": "케이에프피",
    "Kotori": "코토리",
    "Kronies": "크로니즈",
    "Myth": "미스",
    "Otomo": "오토모",
    "PC": "피시",
    "Promise": "프로미스",
    "ReGLOSS": "리글로스",
    "Ruffians": "러피안즈",
    "SorAZ": "소라즈",
    "Takodachi": "타코다치",
    "holoX": "홀로엑스",
}

#: What may stand between a name and its particle.
_CLOSING = re.compile(r"[〉》」』】\])”’\"']*")


def _final(word: str, official: bool) -> int | None:
    """The final consonant of `word` as its number in Hangul, 0 for none, None if unknown."""
    spoken = re.sub(r"[\W_]+$", "", word)
    if official and spoken:
        last = re.split(r"[\s\-#]", spoken)[-1]
        spoken = READINGS.get(last, spoken)
    if not spoken or not "가" <= spoken[-1] <= "힣":
        return None
    return (ord(spoken[-1]) - ord("가")) % 28


def with_particle(word: str, rest: str, *, official: bool = False) -> str:
    """`rest`, opening with the particle that agrees with `word`.

    `official` says that `word` is an official name or tag, and so may be looked up in
    `READINGS`. A skill name that happens to end in the same letters may not.
    """
    final = _final(word, official)
    if final is None:
        return rest

    for forms in (_BOTH_FORMS, _ONE_FORM):
        for closed, opened, pattern in forms:
            if match := pattern.match(rest):
                # `로` also follows a final ㄹ, which is number 8.
                takes_closed = final != 0 and not (closed == "으로" and final == 8)
                return (closed if takes_closed else opened) + rest[match.end():]

    if match := _COPULA.match(rest):
        rest = rest[match.end():]
        if final:
            return "이" + rest
        return _CONTRACTED.get(rest[0], rest[0]) + rest[1:]
    return rest


def agree(text: str, names: dict[str, str], token: re.Pattern[str]) -> str:
    """`text` with the particle after every placeholder fitted to the name it stands for.

    `names` maps each placeholder to the name about to replace it. The placeholders are
    left in place, so a name already put back cannot be taken for a particle.
    """
    for match in reversed(list(token.finditer(text))):
        name = names.get(match.group(0))
        if name is None:
            continue
        end = _CLOSING.match(text, match.end()).end()
        text = text[:end] + with_particle(name, text[end:], official=True)
    return text
