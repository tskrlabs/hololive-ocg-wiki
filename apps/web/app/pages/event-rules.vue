<script setup lang="ts">
/**
 * The official event rules, current and past (ADR 0015).
 *
 * The official site removes a rules notice when its event ends, so the past half of this
 * page is the only place those rules can still be read.
 */
import { DECK_RULES_URL } from "~/composables/siteLinks";

import { pastOnly } from "~/composables/notices";

const { t, locale } = useI18n();
const { siteUrl } = useRuntimeConfig().public;

useSeoMeta({
  title: t("eventRules.title"),
  description: t("eventRules.description"),
  ogTitle: t("eventRules.title"),
  ogDescription: t("eventRules.description"),
  ogType: "website",
  ogUrl: `${siteUrl}/${locale.value}/event-rules`,
});

useHead({
  htmlAttrs: { lang: locale.value },
});

const { current, past, loadCurrent, loadPast } = useNotices();

/** Separately, so one list failing does not hide the other. */
const currentFailed = ref(false);
const pastFailed = ref(false);

async function load() {
  currentFailed.value = pastFailed.value = false;
  await Promise.all([
    loadCurrent().catch(() => (currentFailed.value = true)),
    loadPast().catch(() => (pastFailed.value = true)),
  ]);
}
await load();

const pastShown = computed(() => pastOnly(past.value ?? [], current.value ?? []));

// The notices arrive after the browser has tried the `#anchor`, and the scroll region is
// this page's own element rather than the document (#44), so the jump is made here.
const route = useRoute();
onMounted(() => {
  const id = route.hash.slice(1);
  if (id) document.getElementById(id)?.scrollIntoView();
});
</script>

<template>
  <TextPage :title="$t('eventRules.title')">
    <p class="text-muted-foreground">{{ $t("eventRules.unofficial") }}</p>

    <h2 class="page-h2">
      {{ $t("eventRules.current") }}<small v-if="current">{{ current.length }}</small>
    </h2>
    <div v-if="currentFailed" class="panel">
      <p class="mt-0!">{{ $t("eventRules.error") }}</p>
      <button type="button" class="btn mt-2" @click="load">{{ $t("errors.retry") }}</button>
    </div>
    <p v-else-if="!current?.length" class="panel">{{ $t("eventRules.none") }}</p>
    <div v-else class="grid gap-2.5" data-current>
      <RuleCard
        v-for="notice in current"
        :key="notice.id"
        :notice="notice"
        current
        :open="current.length === 1"
      />
    </div>

    <h2 class="page-h2">
      {{ $t("eventRules.past") }}<small v-if="past">{{ pastShown.length }}</small>
    </h2>
    <div v-if="pastFailed" class="panel">
      <p class="mt-0!">{{ $t("eventRules.error") }}</p>
      <button type="button" class="btn mt-2" @click="load">{{ $t("errors.retry") }}</button>
    </div>
    <p v-else-if="!pastShown.length" class="panel">{{ $t("eventRules.nonePast") }}</p>
    <div v-else class="grid gap-2.5" data-past>
      <RuleCard v-for="notice in pastShown" :key="notice.key" :notice="notice" />
    </div>
    <p class="text-[13px] text-muted-foreground">{{ $t("eventRules.datesNote") }}</p>

    <div class="link-grid">
      <a :href="DECK_RULES_URL" target="_blank" rel="noopener noreferrer">
        {{ $t("deck.officialRules") }}
      </a>
    </div>
  </TextPage>
</template>
