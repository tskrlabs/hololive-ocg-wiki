"""What the site knows about cards beyond the cards themselves (ADR 0017).

Three small R2 artifacts, all optional. The site works without any of them: no colour means
the neutral one, no newest set means no row, no limit entry means the ordinary limit, and no
history means the status page shows the last run only. So none of this is on `Card`, and a
card update that fails to produce it still ships its cards.

- `spotlight.json`: the newest set, the copy limits that differ, and the approved depth art.
- `card-tints.json`: two colours per card, from its art. Separate because it is ten times the
  size, and the list can be drawn before it arrives.
- `updates.json`: what each card update changed, newest first.
"""

from __future__ import annotations

from datetime import date as Date
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import SOURCE_LOCALE, Locale

_STRICT = ConfigDict(extra="forbid")

#: The ordinary limit per card number in a main deck. Only exceptions are published.
DEFAULT_COPY_LIMIT = 4

Hue = Annotated[int, Field(ge=0, le=359)]
#: OKLCH chroma in thousandths, so the file carries integers.
Chroma = Annotated[int, Field(ge=0, le=400)]
#: How far down the art its printed text begins, in percent of the card's height.
DepthLine = Annotated[int, Field(ge=20, le=95)]


class FeaturedSet(BaseModel):
    """The newest large set, for the row at the top of the card list."""

    model_config = _STRICT

    #: What `set_code` filters on, and what the site prints large.
    code: str
    #: The product's name. Japanese is always there; a locale without one falls back to it.
    name: dict[Locale, str]
    #: Cards whose number carries the code: what "show all" returns.
    card_count: int = Field(ge=1)
    #: `image_key`s for the row, rarest first.
    row: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _named_in_source(self) -> "FeaturedSet":
        if not self.name.get(SOURCE_LOCALE):
            raise ValueError(f"featured set {self.code} has no {SOURCE_LOCALE} name")
        return self


class Spotlight(BaseModel):
    """`spotlight.json`, served by `/api/spotlight`."""

    model_config = _STRICT

    generated_at: str
    schema_version: int = 1
    featured: Optional[FeaturedSet] = None
    #: Card number to its limit, only where it is not `DEFAULT_COPY_LIMIT`. 0 is no limit:
    #: the generated TypeScript drops nulls, as `exclude_none` does everywhere else.
    copy_limits: dict[str, Annotated[int, Field(ge=0)]] = Field(default_factory=dict)
    #: Cards whose art may lean, and where their printed text begins. Approved by eye; the
    #: site never guesses this from a rarity.
    depth: dict[str, DepthLine] = Field(default_factory=dict)


class CardTints(BaseModel):
    """`card-tints.json`, served by `/api/card-tints`.

    `image_key` to `[hue, chroma, hue, chroma]`. Lightness is never published: the site fixes
    it, so that text stays readable whatever the art is.
    """

    model_config = _STRICT

    generated_at: str
    schema_version: int = 1
    tints: dict[str, tuple[Hue, Chroma, Hue, Chroma]] = Field(default_factory=dict)


class CardUpdate(BaseModel):
    """One card update, as a player would count it."""

    model_config = _STRICT

    date: Date
    #: Cards on the site after it.
    total: int = Field(ge=0)
    added: int = Field(default=0, ge=0)
    #: The official list changed the card's text or data.
    changed: int = Field(default=0, ge=0)
    #: The card's Q&A was added to or reworded.
    qa: int = Field(default=0, ge=0)
    #: Set folders the added cards are in, most cards first.
    sets: list[str] = Field(default_factory=list)
    #: The cards behind each number. Empty where the history does not know them.
    added_keys: list[str] = Field(default_factory=list)
    changed_keys: list[str] = Field(default_factory=list)
    qa_keys: list[str] = Field(default_factory=list)


class UpdateLog(BaseModel):
    """`updates.json`, served by `/api/updates`. Newest first."""

    model_config = _STRICT

    schema_version: int = 1
    updates: list[CardUpdate] = Field(default_factory=list)

    @model_validator(mode="after")
    def _newest_first(self) -> "UpdateLog":
        dates = [update.date for update in self.updates]
        if dates != sorted(dates, reverse=True) or len(set(dates)) != len(dates):
            raise ValueError("updates must be newest first, one per day")
        return self
