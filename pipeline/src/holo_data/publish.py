"""Upload images and artifacts to R2 (Phase 2).

`publish` deliberately has **no `--confirm` flag**, unlike `translate` and `seed`. D10
gates steps that are costly or irreversible; this is neither. Image keys are immutable by
construction, the diff makes a re-run a no-op, and ~3,000 uploads is 0.3% of the monthly
Class A allowance. A `--confirm` on a harmless command teaches the habit of typing
`--confirm` without reading, which is precisely what must not happen by the time `seed`
asks for it.

What it has instead are three gates that an agent cannot satisfy by adding a flag (D4:
the CLI may be driven by an agent, so the guard rails must be facts rather than
ceremony):

1. **Staleness** — `cards.json` must be newer than the inputs it was built from.
   Publishing a stale artifact is the realistic failure, and `--confirm` would not catch
   it because the person typing it also believes the build is current.
2. **Coverage** — every card's `image_key` must resolve to a local WebP. A missing image
   is a broken tile on the site, and it is free to detect here.
3. **Completeness** — the build must not have dropped any cards. `--allow-unknown-enums`
   unblocks `build` alone; the artifact it produces is short a card the official site
   prints, and this is what stops that reaching R2 (issue #19).

The artifact is also re-validated against the contract before upload, which is where
`CardCollection`'s duplicate-key check fires (F-006).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from holo_schema import CardCollection

from . import notices as notices_module
from . import paths, r2, spotlight
from .build import load as load_build, load_notices, load_past_notices


@dataclass
class StalenessReport:
    artifact: Path
    newer_inputs: list[Path] = field(default_factory=list)

    @property
    def is_stale(self) -> bool:
        return bool(self.newer_inputs)


def check_staleness(artifact: Path | None = None) -> StalenessReport:
    """Is `cards.json` older than anything it was built from?

    Compares against the scrape output and the translation cache — the two inputs
    `build` reads. mtime rather than content hashing: this is a "did you forget to
    re-run build" check, not a security boundary, and a false positive costs one
    command.
    """
    artifact = artifact or paths.cards_json()
    report = StalenessReport(artifact=artifact)

    if not artifact.exists():
        return report

    built_at = artifact.stat().st_mtime
    for candidate in (paths.i18n_file(), paths.cache_file()):
        if candidate.exists() and candidate.stat().st_mtime > built_at:
            report.newer_inputs.append(candidate)

    return report


@dataclass
class PublishPlan:
    """Everything `publish` intends to do, computed before it does any of it."""

    image_uploads: list[r2.UploadItem] = field(default_factory=list)
    images_unchanged: int = 0
    artifact_uploads: list[r2.UploadItem] = field(default_factory=list)
    artifacts_unchanged: int = 0
    missing_images: list[str] = field(default_factory=list)
    orphan_images: list[str] = field(default_factory=list)

    # cards + current notices + set aside is what the official list should add up to.
    cards: int = 0
    current_notices: int = 0
    past_notices: int = 0
    set_aside: int = 0
    untranslated_notices: dict[str, list[str]] = field(default_factory=dict)
    look_images: list[str] = field(default_factory=list)
    incomplete_depth: list[str] = field(default_factory=list)

    @property
    def total_uploads(self) -> int:
        return len(self.image_uploads) + len(self.artifact_uploads)

    @property
    def upload_bytes(self) -> int:
        return sum(
            item.path.stat().st_size
            for item in self.image_uploads + self.artifact_uploads
        )


def check_coverage(card_keys: list[str], local: dict[str, Path]) -> tuple[list[str], list[str]]:
    """Cross-check the card set against the WebP tree, both directions.

    Missing images are a hard failure — they render as broken tiles. Orphans are only
    reported: a leftover file from a delisted card wastes a few hundred KB and is not
    worth blocking a publish over.
    """
    missing = r2.iter_missing_images(iter(card_keys), local)
    expected = {f"{key}.webp" for key in card_keys}
    orphans = sorted(key for key in local if key not in expected)
    return missing, orphans


def check_dropped(collection: CardCollection) -> str | None:
    """Did the build leave cards out? Returns the refusal message, or None.

    `build --allow-unknown-enums` ships the cards that validate and records the ids it
    dropped. Publishing that artifact puts a `cards.json` in R2 describing fewer cards
    than the official site prints, and nothing downstream would say so — `/api/status`
    reads its count straight from the seeded database and would report the short number
    as fact.

    The same refusal lives in `seed.check_gates`, because the same artifact feeds both
    and either path alone would let the gap through. Neither has an override flag: the
    way to clear it is to add the mapping and rebuild, which is the work the dropped
    card is asking for (D4 — gates are facts, not ceremony).
    """
    if not collection.dropped:
        return None

    shown = ", ".join(collection.dropped[:5])
    more = (
        f" (+{len(collection.dropped) - 5} more)" if len(collection.dropped) > 5 else ""
    )
    return (
        f"cards.json records {len(collection.dropped)} dropped card(s): {shown}{more}. "
        "`build --allow-unknown-enums` left them out because they carry a value no "
        "mapping covers. Add the mapping in `mappings.py` (the `transform` report names "
        "the source value the site printed) and re-run `holo-data build`."
    )


def check_archived() -> str | None:
    """Is every built notice in the committed archive? The refusal message, or None.

    `build` writes both, so this only fires when the archive was reverted or left behind
    on another branch. Publishing then would put a notice on the site that nothing keeps.
    """
    archived = {
        (n.image_key, n.translations["ja"].body) for n in notices_module.load_archive()
    }
    missing = sorted(
        {
            n.image_key
            for n in (*load_notices(), *load_past_notices())
            if (n.image_key, n.translations["ja"].body) not in archived
        }
    )
    if not missing:
        return None
    return (
        f"{len(missing)} notice(s) are not in {paths.notice_archive_json()}: "
        f"{', '.join(missing)}. Run `holo-data build` and commit the archive."
    )


def build_plan(s3, config: r2.R2Config, force: bool = False) -> PublishPlan:
    """Diff local state against both buckets without uploading anything."""
    plan = PublishPlan()

    collection = load_build()
    if collection is None:
        raise r2.R2Error(
            f"no build at {paths.cards_json()} — run `holo-data build` first."
        )

    dropped = check_dropped(collection)
    if dropped:
        raise r2.R2Error(dropped)

    unarchived = check_archived()
    if unarchived:
        raise r2.R2Error(unarchived)

    local = r2.local_images(paths.WEBP_DIR)
    # Notices have images too, and they are referenced by `notices.json` rather than by
    # any card. Without them here a notice's artwork is treated as an orphan and never
    # uploaded, so anything rendering the notice shows a broken image — the site-facing
    # half of the F-020 split.
    card_keys = [card.image_key for card in collection.cards]
    current, past = load_notices(), load_past_notices()
    notice_keys = {notice.image_key for notice in (*current, *past)}
    referenced = [*card_keys, *sorted(notice_keys)]

    set_aside = notices_module.load_set_aside()
    plan.cards = len(card_keys)
    plan.current_notices = len(current)
    plan.past_notices = len(past)
    plan.set_aside = len(set_aside)
    plan.untranslated_notices = notices_module.untranslated([*current, *past])

    remote_images = r2.list_objects(s3, config.images_bucket)
    missing, orphans = check_coverage(referenced, local)
    # A notice image counts as covered if it is already in the bucket. The official site
    # removes it with the notice, so a fresh clone cannot scrape it again; `publish` never
    # deletes, so the bucket is where it lives (ADR 0015).
    plan.missing_images = [
        key
        for key in missing
        if not (key in notice_keys and f"{key}.webp" in remote_images)
    ]
    # A set-aside entry's image was scraped but is not published; it is not a leftover.
    aside_images = {f"{entry.get('image_key')}.webp" for entry in set_aside}
    plan.orphan_images = [key for key in orphans if key not in aside_images]

    # Only publish images the build actually references. An orphan is dead weight in
    # the bucket and, unlike a local file, it is not free to leave lying around: it is
    # world-readable at a guessable URL forever.
    publishable = {
        key: path for key, path in local.items() if key in {f"{k}.webp" for k in referenced}
    }

    # Soft copies and depth layers (ADR 0017), under `soft/` and `depth/`.
    look = spotlight.load()
    extra = spotlight.published_images(look)
    plan.look_images = sorted(extra)
    plan.incomplete_depth = spotlight.incomplete_depth(look, remote_images)
    publishable.update(extra)

    plan.image_uploads, plan.images_unchanged = r2.diff(publishable, remote_images, force)

    artifacts: dict[str, Path] = {"cards.json": paths.cards_json()}
    info = paths.info_json()
    if info.exists():
        artifacts["info.json"] = info

    # Rules notices — non-card entries from the official card list, served by
    # /api/notices. Absent on a working directory built before they existed, in which
    # case the endpoint returns an empty list rather than the publish failing.
    notices = paths.notices_json()
    if notices.exists():
        artifacts["notices.json"] = notices

    # Ended notices, served by /api/notices/past. A separate object so that nothing ended
    # can appear in `notices.json`, including through a Worker deployed before this.
    past_notices = paths.past_notices_json()
    if past_notices.exists():
        artifacts["past-notices.json"] = past_notices

    # The site's look and the update history (ADR 0017). All optional, like the notices.
    for name, path in (
        ("spotlight.json", paths.spotlight_json()),
        ("card-tints.json", paths.card_tints_json()),
        ("updates.json", paths.updates_json()),
    ):
        if path.exists():
            artifacts[name] = path

    # Per-locale dropdown values, read by /api/filter-options straight from R2. Written
    # by `build`, so they are absent on a working directory built before Phase 4 — the
    # endpoint 404s rather than the publish failing, and the next `build` supplies them.
    #
    # `status.json` is deliberately not here: it is uploaded by `seed`, which runs after
    # publish, so a copy pushed from here would always describe the previous run.
    for path in sorted((paths.BUILD_DIR / paths.FILTER_OPTIONS_PREFIX).glob("*.json")):
        artifacts[f"{paths.FILTER_OPTIONS_PREFIX}/{path.name}"] = path

    remote_artifacts = r2.list_objects(s3, config.artifacts_bucket)
    plan.artifact_uploads, plan.artifacts_unchanged = r2.diff(
        artifacts, remote_artifacts, force
    )

    return plan
