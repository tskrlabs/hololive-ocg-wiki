<script setup lang="ts">
/**
 * The official event rules, current and past (ADR 0015).
 *
 * The official site removes a rules notice when its event ends, so the past half of this
 * page is the only place those rules can still be read.
 */
import { ArrowLeft } from "lucide-vue-next";

import { pastOnly } from "~/composables/notices";

const { t, locale } = useI18n();
const localePath = useLocalePath();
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
  bodyAttrs: { class: "bg-background" },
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
  <!-- Its own scroll region (#44), like `/about`, `/status` and `/changelog`. -->
  <div class="h-full overflow-y-auto bg-background">
    <div class="sticky top-0 z-10 border-b bg-background/95 backdrop-blur">
      <div class="mx-auto flex max-w-4xl flex-wrap items-center gap-3 px-4 py-3">
        <Button variant="ghost" size="icon" as-child>
          <NuxtLink :to="localePath('/')">
            <ArrowLeft class="h-5 w-5" aria-hidden="true" />
            <span class="sr-only">{{ $t("Card List") }}</span>
          </NuxtLink>
        </Button>
        <h1 class="grow text-lg font-semibold">{{ $t("eventRules.title") }}</h1>
      </div>
    </div>

    <div class="mx-auto flex max-w-4xl flex-col gap-8 px-4 py-6">
      <p v-if="locale !== 'ja'" class="text-sm text-muted-foreground">
        {{ $t("eventRules.unofficial") }}
      </p>

      <section class="flex flex-col gap-4" data-testid="current-notices">
        <h2 class="text-base font-semibold">{{ $t("eventRules.current") }}</h2>
        <NoticeCard v-for="notice in current ?? []" :key="notice.id" :notice="notice" />
        <div v-if="currentFailed" class="text-sm">
          {{ $t("eventRules.error") }}
          <Button variant="outline" size="sm" class="ml-2" @click="load">
            {{ $t("errors.retry") }}
          </Button>
        </div>
        <p v-else-if="!current?.length" class="text-sm text-muted-foreground">
          {{ $t("eventRules.none") }}
        </p>
      </section>

      <section class="flex flex-col gap-4" data-testid="past-notices">
        <div>
          <h2 class="text-base font-semibold">{{ $t("eventRules.past") }}</h2>
          <p class="mt-1 text-xs text-muted-foreground">{{ $t("eventRules.datesNote") }}</p>
        </div>
        <NoticeCard v-for="notice in pastShown" :key="notice.key" :notice="notice" ended />
        <div v-if="pastFailed" class="text-sm">
          {{ $t("eventRules.error") }}
          <Button variant="outline" size="sm" class="ml-2" @click="load">
            {{ $t("errors.retry") }}
          </Button>
        </div>
        <p v-else-if="pastShown.length === 0" class="text-sm text-muted-foreground">
          {{ $t("eventRules.nonePast") }}
        </p>
      </section>
    </div>
  </div>
</template>
