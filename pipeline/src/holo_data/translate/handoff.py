"""Translating through files: write the prompts out, read the replies back in.

The Poe step sends a batch and gets its reply on the same connection. Here whoever
translates works in a folder (a Claude Code session, ADR 0016), and the replies come back
as files, later, perhaps incomplete, perhaps after the data has moved on. So the thing this
module has to guarantee is that **a reply never attaches to the wrong text**:

- **Ids name their text.** `Batch.traceable_ids` puts a fingerprint of the text in every id.
  Two swapped reply files match nothing, where positional ids would match everything.
- **The manifest pins what was sent.** `problems` rebuilds every prompt from the data as it
  is now and compares it with the one exported. A changed string, glossary, term list or
  prompt refuses the whole import: a reply can only be read against the prompt it answers.
- **Only waiting strings are written.** Anything already translated, and any `manual` entry,
  is skipped, which is also what makes a second import of the same replies harmless.

Anything wrong with one reply costs only the strings in it. They stay untranslated, are
listed in `rejects.json`, and can be exported again on their own.

## The job directory

    manifest.json    what was sent; needed by the import
    rejects.json     what the last import did not accept
    job/             the translator's folder, and all it should see
      INSTRUCTIONS.md
      prompts/{locale}/NN-kind.txt
      replies/{locale}/NN-kind.json

The split is deliberate. The manifest is ours, and `job/` must never hold an existing
translation: a translator who has seen one is copying, not translating.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .. import paths
from ..glossary import Glossary
from .batcher import Batch, build_batches, collect_result, parse_reply
from .cache_v2 import TranslationCacheV2
from .mask_table import Restorer, combined_table
from .prompts_v2 import LOCALE_NAMES
from .terms import TermList
from .units import Unit

MANIFEST_VERSION = 1

# Outside the repo, like the cache backups. A session started inside it would load the
# repo's own instructions and could read the cache one folder away.
DEFAULT_JOBS_DIR = Path.home() / ".holo-data" / "translation-jobs"

INSTRUCTIONS = """# Translate these card texts

You are translating the hololive OFFICIAL CARD GAME from Japanese. Everything you need is in
this folder.

1. Take every file in `prompts/<language>/`. Each is a complete prompt: read it in full just
   before you answer it, and follow its rules and its term list.
2. Save the reply at the same path under `replies/`, ending in `.json`:
   `prompts/tc/01-ability_text.txt` becomes `replies/tc/01-ability_text.json`.
3. Finish one language before you start the next, and always translate from the Japanese.

## The reply

One JSON object and nothing else. Its keys are the ids in the prompt's input, copied exactly
(`"0-1a2b3c4d"`), each once. Its values are the translations.

- When the input value is a string, or has `text` and `context`, the value is a string: the
  translation of the text. The context is only there to help you.
- When the input text is an object with `title`, `question` and `answer`, the value is an
  object with exactly the same fields. Translate `question` and `answer`. Copy `title` (a
  number and a date) and, if it is there, `related_cards` unchanged.
- Keep every placeholder such as `[[N0]]` exactly as it is, in the field where it stands.

## Rules

- Write the translations yourself. Do not use other services, and do not look for existing
  translations of these cards anywhere.
- Open nothing outside this folder, and write only in `replies/`.
- At the end, check by script that every prompt has a reply, that each is valid JSON with
  exactly the ids of its prompt, and that every placeholder is still there.
- Report the strings you were unsure about. Leave a string out rather than guess: a missing
  one is simply asked for again.
"""


class HandoffError(RuntimeError):
    """The export or import cannot go ahead. Nothing has been written."""


@dataclass(frozen=True)
class Context:
    """What turns units into prompts and replies into translations."""

    names: Glossary
    tags: Glossary
    terms: TermList

    @classmethod
    def load(cls) -> "Context":
        return cls(Glossary.load("names"), Glossary.load("tags"), TermList.load())

    @property
    def table(self) -> list[tuple[str, str]]:
        return combined_table(self.names, self.tags)

    @property
    def restorer(self) -> Restorer:
        return Restorer(self.names, self.tags)

    def glossary_hash(self) -> str:
        """Covers what is masked and what it is restored to, so not notes or `former`."""
        return _digest(
            [
                [
                    glossary.kind,
                    key,
                    entry.translations,
                    {a.text: a.translations for a in entry.aliases},
                ]
                for glossary in (self.names, self.tags)
                for key, entry in sorted(glossary.entries.items())
            ]
        )

    def terms_hash(self, locales: Iterable[str]) -> str:
        """Covers what the prompts say, not the patterns the later check uses."""
        return _digest({locale: self.terms.pairs(locale) for locale in locales})


@dataclass
class PromptFile:
    """One batch: where its prompt and reply are, and which string each id stands for."""

    name: str
    locale: str
    kind: str
    prompt_sha256: str
    #: id in the prompt -> unit key
    ids: dict[str, str]

    def prompt_path(self, directory: Path) -> Path:
        return directory / "job" / "prompts" / self.locale / f"{self.name}.txt"

    def reply_path(self, directory: Path) -> Path:
        return directory / "job" / "replies" / self.locale / f"{self.name}.json"

    @property
    def label(self) -> str:
        return f"{self.locale}/{self.name}"


@dataclass
class Manifest:
    created_at: str
    glossary_sha256: str
    terms_sha256: str
    files: list[PromptFile]

    @property
    def locales(self) -> list[str]:
        return list(dict.fromkeys(file.locale for file in self.files))

    def unit_counts(self) -> dict[str, int]:
        return {
            locale: sum(len(f.ids) for f in self.files if f.locale == locale)
            for locale in self.locales
        }

    def keys(self) -> set[tuple[str, str]]:
        return {(f.locale, key) for f in self.files for key in f.ids.values()}

    def save(self, directory: Path) -> None:
        _write_json(
            directory / "manifest.json", {"version": MANIFEST_VERSION, **asdict(self)}
        )

    @classmethod
    def load(cls, directory: Path) -> "Manifest":
        path = directory / "manifest.json"
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise HandoffError(f"no manifest at {path}") from None
        except ValueError as exc:
            raise HandoffError(f"{path} is not valid JSON: {exc}") from None
        if raw.get("version") != MANIFEST_VERSION:
            raise HandoffError(
                f"{path} is version {raw.get('version')}, expected {MANIFEST_VERSION}"
            )
        return cls(
            created_at=raw["created_at"],
            glossary_sha256=raw["glossary_sha256"],
            terms_sha256=raw["terms_sha256"],
            files=[PromptFile(**file) for file in raw["files"]],
        )


@dataclass
class Reject:
    locale: str
    key: str
    file: str
    reason: str
    japanese: Any


@dataclass
class ImportResult:
    #: locale -> unit key -> translation
    accepted: dict[str, dict[str, Any]] = field(default_factory=dict)
    rejects: list[Reject] = field(default_factory=list)
    #: Strings in the job that were no longer waiting, per locale.
    skipped: dict[str, int] = field(default_factory=dict)


# --- export --------------------------------------------------------------------


def plan(waiting: dict[str, list[Unit]], context: Context) -> dict[str, list[Batch]]:
    """The batches an export would write, per locale. Writes nothing."""
    table = context.table
    return {
        locale: build_batches(
            units,
            locale,
            table,
            terms=context.terms.pairs(locale),
            traceable_ids=True,
        )
        for locale, units in waiting.items()
        if units
    }


def new_directory(now: datetime | None = None) -> Path:
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    return DEFAULT_JOBS_DIR / stamp


def export(
    batches: dict[str, list[Batch]], context: Context, directory: Path
) -> Manifest:
    """Write the translator's folder and the manifest beside it."""
    directory = directory.expanduser().resolve()
    if directory.is_relative_to(paths.REPO_ROOT.resolve()):
        raise HandoffError(
            f"{directory} is inside the repo, where a translator would find existing "
            "translations. Choose a folder outside it."
        )
    if directory.exists() and any(
        (directory / name).exists() for name in ("job", "manifest.json")
    ):
        raise HandoffError(
            f"{directory} already holds a job. Choose another folder, so that its "
            "replies are not lost."
        )

    files: list[PromptFile] = []
    for locale, locale_batches in batches.items():
        (directory / "job" / "replies" / locale).mkdir(parents=True)
        (directory / "job" / "prompts" / locale).mkdir(parents=True)
        for number, batch in enumerate(locale_batches, 1):
            prompt = batch.prompt()
            file = PromptFile(
                name=f"{number:02d}-{batch.kind}",
                locale=locale,
                kind=batch.kind,
                prompt_sha256=_sha256(prompt),
                ids={batch.id_of(i): item.unit.key for i, item in enumerate(batch.items)},
            )
            file.prompt_path(directory).write_text(prompt, encoding="utf-8")
            files.append(file)

    (directory / "job" / "INSTRUCTIONS.md").write_text(INSTRUCTIONS, encoding="utf-8")
    manifest = Manifest(
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        glossary_sha256=context.glossary_hash(),
        terms_sha256=context.terms_hash(batches),
        files=files,
    )
    manifest.save(directory)
    return manifest


# --- import --------------------------------------------------------------------


def problems(
    manifest: Manifest, directory: Path, units: dict[str, Unit], context: Context
) -> tuple[list[str], list[Batch]]:
    """Every way the data no longer matches what was exported, and the rebuilt batches.

    Strings *added* since the export are not a problem: nothing in the job refers to them,
    and they simply keep waiting.
    """
    found: list[str] = []
    if unknown := set(manifest.locales) - LOCALE_NAMES.keys():
        return [f"unknown language: {', '.join(sorted(unknown))}"], []
    if manifest.glossary_sha256 != context.glossary_hash():
        found.append("the glossary (names or tags) has changed since the export")
    if manifest.terms_sha256 != context.terms_hash(manifest.locales):
        found.append("the term list has changed since the export")

    batches: list[Batch] = []
    table = context.table
    for file in manifest.files:
        missing = [key for key in file.ids.values() if key not in units]
        if missing:
            found.append(
                f"{file.label}: {len(missing)} string(s) are gone from the scrape or have "
                f"changed, e.g. {missing[0][:40]}"
            )
            continue

        # One batch by construction: the budget that split them was the export's.
        rebuilt = build_batches(
            [units[key] for key in file.ids.values()],
            file.locale,
            table,
            char_budget=10**12,
            terms=context.terms.pairs(file.locale),
            traceable_ids=True,
        )
        if len(rebuilt) != 1:
            found.append(f"{file.label}: the manifest mixes kinds of text, or has none")
            continue
        batch = rebuilt[0]
        batches.append(batch)

        now = {batch.id_of(i): item.unit.key for i, item in enumerate(batch.items)}
        if now != file.ids:
            found.append(f"{file.label}: the ids no longer match their strings")
        elif _sha256(batch.prompt()) != file.prompt_sha256:
            found.append(f"{file.label}: the pipeline would now write a different prompt")

        try:
            on_disk = file.prompt_path(directory).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            found.append(f"{file.label}: the exported prompt file is missing or unreadable")
        else:
            if _sha256(on_disk) != file.prompt_sha256:
                found.append(f"{file.label}: the exported prompt file was edited")

    return found, batches


def read_replies(
    manifest: Manifest,
    directory: Path,
    batches: list[Batch],
    cache: TranslationCacheV2,
    restorer: Restorer,
) -> ImportResult:
    """Run the Poe step's reply checks over the files. Writes nothing.

    `batches` is what `problems` rebuilt, in manifest order.
    """
    result = ImportResult()
    owner = {(f.locale, id_): f.label for f in manifest.files for id_ in f.ids}

    for file, batch in zip(manifest.files, batches, strict=True):
        waiting = {
            item.unit.key: item.unit
            for item in batch.items
            if cache.is_waiting(file.locale, item.unit)
        }
        skipped = batch.size - len(waiting)
        if skipped:
            result.skipped[file.locale] = result.skipped.get(file.locale, 0) + skipped
        if not waiting:
            continue

        reasons: dict[str, str]
        accepted: dict[str, Any] = {}
        try:
            reply = parse_reply(file.reply_path(directory).read_text(encoding="utf-8"))
        except FileNotFoundError:
            reasons = dict.fromkeys(waiting, "no reply file")
        except (OSError, ValueError) as exc:  # includes bad UTF-8 and bad JSON
            reasons = dict.fromkeys(waiting, f"the reply file cannot be read: {exc}")
        else:
            collected = collect_result(batch, reply, restorer)
            accepted, reasons = collected.translations, collected.rejected
            if not reply.keys() & file.ids.keys():
                belongs = {
                    label
                    for (_, id_), label in owner.items()
                    if id_ in reply and label != file.label
                }
                if belongs:
                    reasons = dict.fromkeys(
                        waiting, f"this is the reply to {', '.join(sorted(belongs))}"
                    )

        for key, unit in waiting.items():
            if key in accepted:
                result.accepted.setdefault(file.locale, {})[key] = accepted[key]
            else:
                result.rejects.append(
                    Reject(file.locale, key, file.label, reasons[key], unit.value)
                )
    return result


def save_rejects(directory: Path, rejects: list[Reject]) -> None:
    """Record what is still missing. Written even when empty, which says it was checked."""
    _write_json(directory / "rejects.json", {"rejects": [asdict(r) for r in rejects]})


def load_rejects(directory: Path) -> dict[str, set[str]]:
    """`locale -> unit keys` that the last import of this job did not accept."""
    path = directory / "rejects.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HandoffError(f"no {path}: import that job first") from None
    out: dict[str, set[str]] = {}
    for reject in raw["rejects"]:
        out.setdefault(reject["locale"], set()).add(reject["key"])
    return out


# --- helpers -------------------------------------------------------------------


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _digest(value: Any) -> str:
    return _sha256(json.dumps(value, ensure_ascii=False, sort_keys=True))


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
