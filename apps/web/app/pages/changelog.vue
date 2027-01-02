<script setup lang="ts">
/**
 * What changed, and when.
 *
 * **A page with a URL, for the same reason `/about` is one (ADR 0009 D27).** A release is
 * the thing you link to — from the Discord, from an issue reply saying "this is fixed in
 * 2.0" — and a dialog or a toast cannot be linked to. It is also the surface that tells a
 * returning reader why the site looks different, which is the question a rebuild creates
 * and nothing else on the site answers.
 *
 * **The entries are imported, not fetched** (`content/changelog.json`, via the `#content`
 * alias). `info.json` is fetched from R2 because editorial prose about the project can
 * meaningfully be corrected between deploys; a release note describes what a particular
 * build changed, so decoupling it from the build only creates the state where the page
 * claims a feature the running code does not have. Importing also means there is no
 * loading state, no error state, and no empty page when a request fails — under
 * `ssr: false` the markup is in the bundle.
 *
 * **The entries are English only, and the page says so**, exactly like the privacy section
 * on `/about`. `contract.test.ts` sweeps every UI key across all seven locales, so a
 * translated changelog would be seven files edited per release — a tax on writing one at
 * all. The chrome (title, back, headings, the note itself) *is* translated, because that
 * is the part a reader needs to navigate rather than to read.
 */
import { GITHUB_URL } from "~/composables/siteLinks";

import changelog from "#content/changelog.json";

const { t, locale } = useI18n();
const { siteUrl } = useRuntimeConfig().public;

useSeoMeta({
  title: t("changelog.title"),
  description: t("changelog.description"),
  ogTitle: t("changelog.title"),
  ogDescription: t("changelog.description"),
  ogType: "website",
  ogUrl: `${siteUrl}/${locale.value}/changelog`,
});

useHead({
  htmlAttrs: { lang: locale.value },
});

type ChangeKind = "added" | "changed" | "fixed";

interface Change {
  kind: ChangeKind;
  text: string;
}

/**
 * No `known` field, deliberately.
 *
 * Open gaps are stated in the GitHub release body (`docs/releases/`), which is read by
 * people deciding whether to contribute — the audience a caveat is useful to. On the
 * player-facing page it read as a list of reasons not to trust the thing they are already
 * using, next to the entry saying it was fixed.
 *
 * The field is absent from the type rather than merely unrendered: an optional key nothing
 * reads is one a future release fills in and silently loses.
 */
interface Release {
  version: string;
  date: string;
  title: string;
  summary: string;
  changes: Change[];
}

/**
 * Newest first — the order in the file, not a sort.
 *
 * Sorting would need a comparator over a version string, which is a small parser with its
 * own bugs, to re-derive an order the author already knows. The file is the running order;
 * `content/README.md` says so.
 */
const releases = changelog.releases as Release[];

/**
 * The order the three groups appear in, and the only thing that orders them.
 *
 * Within a release the file's order does *not* reach the reader — grouping necessarily
 * reorders, and v2.0.0 shipped its eight entries interleaved
 * (`added, added, fixed, fixed, changed, fixed, changed, added`). What a release means is
 * carried by its `summary`, which is prose and stays where the author put it; the entries
 * below it are a list, and a list of eight with the same three labels repeated in no
 * pattern is harder to read than three short lists. `content/README.md` says so, because
 * otherwise the next author orders their entries to tell a story and loses it silently.
 *
 * Added first: it is what a returning reader came for. Fixed last: it is the group that
 * grows without bound across releases and reads as a footnote by the third one.
 */
const KIND_ORDER: readonly ChangeKind[] = ["added", "changed", "fixed"];

interface ChangeGroup {
  kind: ChangeKind;
  texts: string[];
}

/**
 * The changes of one release, bucketed by kind, in `KIND_ORDER`.
 *
 * A kind with no entries is absent rather than empty — v2.0.1 has no `changed`, and an
 * empty "Changed" heading states that something was omitted rather than that nothing
 * happened. Built with a `Map` seeded from `KIND_ORDER` so the output order comes from
 * the constant rather than from whichever kind the release happened to use first.
 */
function groupChanges(changes: Change[]): ChangeGroup[] {
  const buckets = new Map<ChangeKind, string[]>(KIND_ORDER.map((kind) => [kind, []]));

  for (const change of changes) {
    // An unrecognised `kind` would otherwise vanish here. The type says it cannot happen;
    // the file is hand-edited, so it can. Bucketing it under its own key keeps the entry
    // on the page — a typo'd label is a visible defect, a dropped release note is not.
    const bucket = buckets.get(change.kind) ?? [];
    bucket.push(change.text);
    buckets.set(change.kind, bucket);
  }

  return [...buckets].filter(([, texts]) => texts.length > 0).map(([kind, texts]) => ({ kind, texts }));
}

/** "3 Aug 2026", in the reader's locale — a date is a fact, not prose. */
function formatDate(iso: string): string {
  const date = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(locale.value, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}
</script>

<template>
  <TextPage :title="$t('changelog.title')">
    <StatusTabs page="changelog" />
    <p v-if="locale !== 'en'" class="text-[13px] text-muted-foreground italic">
      {{ $t("about.englishOnlyNote") }}
    </p>

    <section v-for="(release, i) in releases" :key="release.version" class="release" lang="en">
      <p class="mt-0! text-[13px] text-muted-foreground">
        {{ formatDate(release.date) }} · v{{ release.version }}
      </p>
      <h2 class="page-h2 mt-0.5!">{{ release.title }}</h2>
      <p class="mt-0!">{{ release.summary }}</p>
      <details :open="i < 2">
        <summary class="summary" :lang="locale">{{ $t("changelog.whatChanged") }}</summary>
        <template v-for="group in groupChanges(release.changes)" :key="group.kind">
          <h3 class="mt-2 text-[13px] font-bold" :lang="locale">
            {{ $t(`changelog.kind.${group.kind}`) }}
          </h3>
          <ul>
            <li v-for="text in group.texts" :key="text">{{ text }}</li>
          </ul>
        </template>
      </details>
    </section>

    <div class="link-grid">
      <a :href="`${GITHUB_URL}/releases`" target="_blank" rel="noopener noreferrer">
        {{ $t("changelog.onGithub") }}
      </a>
    </div>
  </TextPage>
</template>

<style scoped>
.release {
  padding: 20px 0;
  border-top: 1px solid var(--border);
}
.release li {
  position: relative;
  margin-top: 6px;
  padding-left: 16px;
}
.release li::before {
  content: "";
  position: absolute;
  top: 0.65em;
  left: 2px;
  width: 6px;
  height: 6px;
  border-radius: 9px;
  background: var(--border-strong);
}
</style>
