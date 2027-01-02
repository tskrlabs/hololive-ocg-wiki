<script setup lang="ts">
/**
 * What changed about the cards, for a player (ADR 0009 D26, ADR 0017 D7).
 *
 * `/api/updates` is the history and `/api/status` the last run. The history is new and may be
 * missing; then the page says what the last run alone can tell.
 */
import type { CardUpdate, UpdateLog } from "@holo/schema";
import { OFFICIAL_CARD_LIST } from "~/composables/siteLinks";
import type { StatusReport } from "~/types/status";

const { t, locale } = useI18n();
const { cardPath } = useCardRoute();
const { featured } = useLook();

useSeoMeta({ title: t("status.title"), description: t("status.description") });
useHead({ htmlAttrs: { lang: locale.value } });

const [{ data: status, error }, { data: log }] = await Promise.all([
  useAsyncData<StatusReport>("status", () => $fetch<StatusReport>("/api/status")),
  useAsyncData<UpdateLog>("updates", () => $fetch<UpdateLog>("/api/updates").catch(() => ({ updates: [] }))),
]);

const number = (value: number) => value.toLocaleString(locale.value);
const day = (value: string, options: Intl.DateTimeFormatOptions = {}) =>
  new Date(value.length > 10 ? value : `${value}T00:00:00Z`).toLocaleDateString(locale.value, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: value.length > 10 ? undefined : "UTC",
    ...options,
  });

/** The last run as an entry, when the history does not have it. */
const last = computed<CardUpdate | null>(() => {
  const report = status.value;
  if (!report) return null;
  const keys = (list?: { image_key?: string | null }[]) =>
    (list ?? []).flatMap((entry) => (entry.image_key ? [entry.image_key] : []));
  return {
    date: report.generated_at.slice(0, 10),
    total: report.counts.total,
    added: report.counts.source_added ?? 0,
    changed: report.counts.source_changed ?? 0,
    qa: report.counts.faq_changed ?? 0,
    sets: [...new Set(keys(report.source_added).map((key) => key.split("/")[0]!))],
    added_keys: keys(report.source_added),
    changed_keys: keys(report.source_changed),
    qa_keys: keys(report.faq_changed),
  };
});
const updates = computed<CardUpdate[]>(() => {
  const history = log.value?.updates ?? [];
  const news = last.value;
  const isNews = news && ((news.added ?? 0) || (news.changed ?? 0) || (news.qa ?? 0));
  return isNews && !history.some((update) => update.date >= news.date) ? [news, ...history] : history;
});

const lines = (update: CardUpdate) =>
  [
    { count: update.added ?? 0, text: "status.source.added", keys: update.added_keys },
    { count: update.changed ?? 0, text: "status.source.edited", keys: update.changed_keys },
    { count: update.qa ?? 0, text: "status.source.faq", keys: update.qa_keys },
  ].filter((line) => line.count > 0);

/** A printing's own name, which needs no lookup: `hBP10-052 UR`. */
const keyLabel = (key: string) => key.split("/")[1]!.replace(/_/, " ").replaceAll("_", " ");
/** A list of 1,114 cards is no news to read. */
const SHOWN = 60;
</script>

<template>
  <TextPage :title="$t('status.title')">
    <StatusTabs page="status" />

    <div v-if="error" class="panel mt-4">
      <p class="page-h3 mt-0!">{{ $t("errors.status.title") }}</p>
      <p>{{ $t("errors.status.detail") }}</p>
    </div>
    <div v-else-if="status" class="facts">
      <div>
        <b>{{ day(status.generated_at, { year: undefined }) }}</b>{{ $t("status.lastUpdated") }}
      </div>
      <div>
        <b>{{ number(status.counts.total) }}</b>{{ $t("status.sameAsOfficial") }}
      </div>
      <div v-if="featured">
        <b>{{ featured.code }}</b>{{ $t("status.newestSet", { count: number(featured.card_count) }) }}
      </div>
    </div>

    <h2 class="page-h2">{{ $t("status.updates") }}</h2>
    <p v-if="!updates.length">{{ $t("status.source.quiet") }}</p>
    <ol v-else class="updates" data-updates>
      <li v-for="update in updates" :key="update.date">
        <span class="text-muted-foreground">{{ day(update.date) }}</span>
        <div>
          <b v-if="update.sets?.length">{{ update.sets.join(", ") }}</b>
          <details v-for="line in lines(update)" :key="line.text">
            <summary class="summary">
              {{ number(line.count) }} {{ $t(line.text) }}
            </summary>
            <p v-if="line.keys?.length" class="keys">
              <NuxtLink v-for="key in line.keys.slice(0, SHOWN)" :key="key" :to="cardPath(key)">
                {{ keyLabel(key) }}
              </NuxtLink>
              <span v-if="line.count > Math.min(SHOWN, line.keys.length)">
                {{ $t("status.source.more", { count: number(line.count - Math.min(SHOWN, line.keys.length)) }) }}
              </span>
            </p>
          </details>
          <span class="text-[13px] text-muted-foreground">
            {{ $t("status.inTotal", { count: number(update.total) }) }}
          </span>
        </div>
      </li>
    </ol>

    <p class="text-[13px] text-muted-foreground">{{ $t("status.where") }}</p>
    <div class="link-grid">
      <a :href="OFFICIAL_CARD_LIST" target="_blank" rel="noopener noreferrer">
        {{ $t("status.officialList") }}
      </a>
    </div>
  </TextPage>
</template>

<style scoped>
.facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 10px;
  margin-top: 14px;
}
.facts > div {
  padding: 14px 18px;
  border-radius: 16px;
  background: var(--card);
}
.facts b {
  display: block;
  font-size: 30px;
  font-weight: 900;
  font-stretch: 115%;
  line-height: 1.15;
  letter-spacing: -0.02em;
}
.updates > li {
  display: grid;
  grid-template-columns: 108px minmax(0, 1fr);
  gap: 12px;
  max-width: none;
  padding: 12px 0;
  border-top: 1px solid var(--border);
}
.keys {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 14px;
  margin: 0 0 8px;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
.keys > * {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
}
.keys > a {
  text-decoration: underline;
  text-underline-offset: 4px;
  text-decoration-thickness: 1px;
}
@media (max-width: 767px) {
  .updates > li {
    grid-template-columns: 1fr;
    gap: 2px;
  }
}
</style>
