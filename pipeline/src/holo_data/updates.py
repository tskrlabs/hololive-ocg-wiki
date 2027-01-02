"""The history of card updates, for the status page (ADR 0017).

`status.json` describes the last run only and lists at most 100 cards, so a player who was
away for a month could not see what they missed. This keeps one entry per update, newest
first, with the cards behind each number.

**A committed file, written by `seed --confirm`**, for the reason the notice archive is one:
nothing can rebuild it. The database keeps no history, and the official list does not say when
a card appeared. `publish` uploads it too, so a run that only publishes still carries it.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timezone
from pathlib import Path

from holo_schema import Card, CardUpdate, UpdateLog

from . import paths
from .spotlight import set_folder


def load(path: Path | None = None) -> UpdateLog:
    path = path or paths.updates_json()
    if not path.exists():
        return UpdateLog()
    return UpdateLog.model_validate_json(path.read_text(encoding="utf-8"))


def save(log: UpdateLog, path: Path | None = None) -> Path:
    path = path or paths.updates_json()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = log.model_dump(mode="json", exclude_none=True, exclude_defaults=False)
    for update in payload["updates"]:
        for name in [k for k, v in update.items() if v in (0, []) and k != "total"]:
            del update[name]
    lines = ",\n".join(
        "    " + json.dumps(update, ensure_ascii=False, separators=(", ", ": "))
        for update in payload["updates"]
    )
    body = f"[\n{lines}\n  ]" if lines else "[]"
    path.write_text(
        f'{{\n  "schema_version": {payload["schema_version"]},\n  "updates": {body}\n}}\n',
        encoding="utf-8",
    )
    return path


def sets_of(keys: Iterable[str]) -> list[str]:
    """The set folders of these cards, most cards first."""
    return [name for name, _ in sorted(
        Counter(map(set_folder, keys)).items(), key=lambda item: (-item[1], item[0])
    )]


def entry(
    day: date,
    total: int,
    added: Sequence[str] = (),
    changed: Sequence[str] = (),
    qa: Sequence[str] = (),
) -> CardUpdate:
    added, changed, qa = (sorted(set(keys)) for keys in (added, changed, qa))
    return CardUpdate(
        date=day,
        total=total,
        added=len(added),
        changed=len(changed),
        qa=len(qa),
        sets=sets_of(added),
        added_keys=added,
        changed_keys=changed,
        qa_keys=qa,
    )


def record(log: UpdateLog, update: CardUpdate) -> UpdateLog:
    """Add an update. A second run on the same day joins the first.

    A seed that stopped halfway is run again, and the reader should see one update with all
    its cards rather than two halves.
    """
    if not (update.added or update.changed or update.qa):
        return log
    same = next((u for u in log.updates if u.date == update.date), None)
    if same is not None:
        update = entry(
            update.date,
            update.total,
            [*same.added_keys, *update.added_keys],
            [*same.changed_keys, *update.changed_keys],
            [*same.qa_keys, *update.qa_keys],
        )
    rest = [u for u in log.updates if u.date != update.date]
    return UpdateLog(updates=sorted([update, *rest], key=lambda u: u.date, reverse=True))


def from_plan(plan, cards: Iterable[Card], now: datetime | None = None) -> CardUpdate:
    """What a seed run changed, from its own diff. The source's words, not the database's.

    `source_*` and `faq_changed`, not `new`/`changed`: a re-translation touches every row and
    is not news to a player (ADR 0009 D26).
    """
    keys = {card.id: card.image_key for card in cards}

    def of(rows) -> list[str]:
        return [keys[row.id] for row in rows if row.id in keys]

    return entry(
        (now or datetime.now(timezone.utc)).date(),
        plan.incoming_count,
        of(plan.source_added),
        of(plan.source_changed),
        of(plan.faq_changed),
    )
