"""Fill gaps in `content/updates.json` from the history of `card-urls.json`.

`seed` keeps the update history from now on. This is for updates made before it did, or by a
checkout that did not have it yet: every card update commits `card-urls.json`, so git knows
which cards arrived on which day. It does not know about reworded cards or Q&A; `--before`, `--after` and
`--day` find those by comparing two `cards.json`.

    uv run python pipeline/scripts/backfill_updates.py             # show what is missing
    uv run python pipeline/scripts/backfill_updates.py --write

Safe to run again: a day already in the history is left alone.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import date
from pathlib import Path

from holo_schema import CardCollection, UpdateLog

from holo_data import paths, updates

URLS = "packages/schema/data/card-urls.json"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=paths.REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout


def from_git() -> list[tuple[date, set[str]]]:
    """Every committed card list, oldest first."""
    out = []
    for line in git("log", "--reverse", "--format=%H %as", "--", URLS).splitlines():
        commit, day = line.split()
        entries = json.loads(git("show", f"{commit}:{URLS}"))
        out.append((date.fromisoformat(day), {entry["image_key"] for entry in entries}))
    return out


def rewritten(before: Path, after: Path) -> tuple[list[str], list[str]]:
    """Cards whose own text, and whose Q&A, differ between two `cards.json`."""
    old, new = (
        {c.image_key: c for c in CardCollection.model_validate_json(p.read_text("utf-8")).cards}
        for p in (before, after)
    )
    changed, qa = [], []
    for key in old.keys() & new.keys():
        a, b = old[key].model_dump(mode="json"), new[key].model_dump(mode="json")
        faq = [[t.pop("qa_items", None) for t in c["translations"].values()] for c in (a, b)]
        if faq[0] != faq[1]:
            qa.append(key)
        if a != b:
            changed.append(key)
    return changed, qa


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--before", type=Path, help="cards.json before an update")
    parser.add_argument("--after", type=Path, help="cards.json after it")
    parser.add_argument("--day", type=date.fromisoformat, help="the day of that update")
    args = parser.parse_args()

    log = updates.load()
    have = {update.date for update in log.updates}
    found = []
    history = from_git()
    for (_, old), (day, new) in zip(history, history[1:]):
        if day not in have and new - old:
            found.append(updates.entry(day, len(new), added=sorted(new - old)))

    if args.before and args.after and args.day and args.day not in have:
        changed, qa = rewritten(args.before, args.after)
        total = len(CardCollection.model_validate_json(args.after.read_text("utf-8")).cards)
        found.append(updates.entry(args.day, total, changed=changed, qa=qa))

    for update in found:
        print(f"{update.date}  +{update.added} cards, {update.changed} changed, {update.qa} Q&A")
    if not found:
        print("nothing missing")
        return
    if args.write:
        merged = UpdateLog(
            updates=sorted([*log.updates, *found], key=lambda u: u.date, reverse=True)
        )
        print(f"wrote {updates.save(merged)}")


if __name__ == "__main__":
    main()
