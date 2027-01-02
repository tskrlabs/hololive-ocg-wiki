<script setup lang="ts">
/**
 * "All cards" or the results of a filter: heading, active filters, list, and what to say when
 * there is no list (ADR 0009 D17).
 */
import { RotateCcw, TriangleAlert } from "lucide-vue-next";

import { gridGeometry } from "~/composables/gridColumns";
import { noticesForSet, noticeText } from "~/composables/notices";
import type { Locales } from "~/types/card";

const PAGE_SIZE = 200;

const { t, locale } = useI18n();
const localePath = useLocalePath();
const filter = useFilter();
const cardQuery = useCardQuery();
const results = useResults();
const { current: notices, loadCurrent } = useNotices();

const state = cardQuery.state;
const cards = cardQuery.cards;
const hasMore = computed(() => cards.value.length < cardQuery.total.value);

const load = () =>
  cardQuery.getFilteredCards(filter.filter.value, locale.value as Locales, 1, PAGE_SIZE);

/**
 * On arrival, only fetch when there is nothing to show.
 *
 * ⚠️ `load` replaces the list with its first page. Back from a card, that would cut a list that
 * had grown to three pages down to one, and the reader would land near the end of it (#59).
 * `error` and `empty` fetch again: a failed list must not stay failed for the whole visit.
 */
onMounted(() => {
  const { status } = state.value;
  if (status === "idle" || status === "error" || status === "empty") void load();
  else if (cards.value[0] && cards.value[0].locale !== locale.value) void load();
});
watch(() => filter.filter.value, () => void load(), { deep: true });
watch(locale, () => {
  cardQuery.clearCache();
  void load();
});

const loadMore = () => {
  if (cardQuery.isLoading.value || !hasMore.value) return;
  void cardQuery.loadMore(
    filter.filter.value,
    locale.value as Locales,
    cardQuery.page.value + 1,
    PAGE_SIZE,
  );
};

const section = ref<HTMLElement | null>(null);
/** Results that were asked for come into view once they are there. */
watch(
  [() => state.value.status, results.wanted],
  async ([status]) => {
    if (status === "loading" || status === "refiltering") return;
    await nextTick();
    results.arrive(section.value);
  },
  { immediate: true, flush: "post" },
);

const isFiltered = computed(() => filter.isFiltered());
const count = computed(() => cardQuery.total.value.toLocaleString(locale.value));

/** An event's filter explains itself: its rules are on a page of their own. */
const event = computed(() =>
  noticesForSet(notices.value ?? [], filter.filter.value.set)[0] ?? null,
);
watch(() => filter.filter.value.set, (set) => { if (set) void loadCurrent().catch(() => {}); }, {
  immediate: true,
});

const skeletons = computed(() => gridGeometry(Math.min(window.innerWidth, 1432)).columns * 3);

/** Said once per change. The placeholders are silent so that this is all a reader hears. */
const message = computed(() => {
  const now = state.value;
  switch (now.status) {
    case "loading":
      return t("Loading cards");
    case "refiltering":
      return t("Applying filters");
    case "ready":
      return t("{total} cards", { total: count.value });
    case "empty":
      return t("No cards found");
    case "error":
      return t(`errors.cards.${now.kind}.title`);
    default:
      return "";
  }
});
const reset = () => filter.clear(undefined, true);
</script>

<template>
  <section ref="section" class="results" :aria-busy="state.status === 'refiltering'" data-results>
    <header>
      <h2 class="results-title" tabindex="-1">
        {{ isFiltered ? $t("list.results") : $t("list.all") }}
      </h2>
      <p v-if="state.status === 'ready' || state.status === 'refiltering'" class="text-muted-foreground">
        {{ $t("{total} cards", { total: count }) }}
      </p>
      <FilterTokens />
    </header>
    <p class="sr-only" role="status" aria-live="polite">{{ message }}</p>

    <p v-if="event" class="panel mx-2 mb-3.5">
      <b>{{ noticeText(event, locale).title }}</b> ·
      <NuxtLink class="text-link" :to="localePath('/event-rules')">
        {{ $t("eventRules.show") }}
      </NuxtLink>
    </p>

    <!-- New results are on their way: a thin line, and the old ones stay readable. -->
    <div class="h-0.5 overflow-hidden" aria-hidden="true">
      <div v-if="state.status === 'refiltering'" class="progress" />
    </div>

    <div v-if="state.status === 'loading' || state.status === 'idle'" class="placeholders" aria-hidden="true">
      <div v-for="n in skeletons" :key="n"><div class="placeholder" /></div>
    </div>

    <template v-else-if="cards.length > 0">
      <CardGrid
        :cards="cards"
        :has-more="hasMore"
        class="transition-opacity"
        :class="{ 'pointer-events-none opacity-60': state.status === 'refiltering' }"
        @end="loadMore"
      />
      <div v-if="cardQuery.isAppending.value" class="h-0.5 overflow-hidden" aria-hidden="true">
        <div class="progress" />
      </div>
    </template>

    <!-- The fetch failed. Before the empty state: no filter change reaches a network error (#45). -->
    <div v-else-if="state.status === 'error'" class="message">
      <TriangleAlert class="size-6" aria-hidden="true" />
      <p class="page-h3">{{ $t(`errors.cards.${state.kind}.title`) }}</p>
      <p class="text-muted-foreground">{{ $t(`errors.cards.${state.kind}.detail`) }}</p>
      <button type="button" class="btn" @click="load">{{ $t("errors.retry") }}</button>
    </div>

    <div v-else class="message">
      <p class="page-h3">{{ $t("No cards found") }}</p>
      <p class="text-muted-foreground">{{ $t("Try adjusting your filters") }}</p>
      <button type="button" class="btn" @click="reset">
        <RotateCcw aria-hidden="true" />{{ $t("Reset") }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.results {
  max-width: 1480px;
  min-height: 60dvh;
  margin: 0 auto;
  padding: 20px 24px calc(210px + env(safe-area-inset-bottom));
}
header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  padding: 0 8px 14px;
}
.results-title {
  font-size: 26px;
  font-weight: 850;
  font-stretch: 115%;
  letter-spacing: -0.02em;
}
:is(:lang(zh), :lang(ja), :lang(ko), :lang(th)) .results-title {
  font-weight: 700;
  letter-spacing: 0;
}
.placeholders {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(192px, 1fr));
}
.placeholders > div {
  padding: 6px 6px 52px;
}
.placeholder {
  aspect-ratio: 400 / 559;
  border-radius: 4.6% / 3.3%;
  background: var(--muted);
  animation: placeholder 1.5s ease-in-out infinite alternate;
}
@keyframes placeholder {
  to { opacity: 0.5; }
}
.progress {
  width: 33%;
  height: 100%;
  background: color-mix(in oklab, var(--foreground) 40%, transparent);
  animation: progress 1.2s ease-in-out infinite;
}
@keyframes progress {
  from { transform: translateX(-100%); }
  to { transform: translateX(400%); }
}
.message {
  display: grid;
  justify-items: center;
  gap: 10px;
  padding: 48px 24px;
  text-align: center;
}
@media (max-width: 767px) {
  .results {
    padding: 6px 6px calc(190px + env(safe-area-inset-bottom));
  }
  header {
    padding-inline: 10px;
  }
  .placeholders {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
