<script setup lang="ts">
/**
 * The rules of the event whose filter is applied, above the results.
 *
 * Follows the **applied** filter, not the draft: it explains the cards on screen. Closed by
 * default so the results stay in view on a phone.
 *
 * A failed fetch shows nothing. The filter works without this, and an error here would sit
 * on top of results that are correct.
 */
import { ChevronRight, ExternalLink, ScrollText } from "lucide-vue-next";

import {
  noticeAnchor,
  noticeEvent,
  noticesForSet,
  noticeText,
  officialNoticeUrl,
} from "~/composables/notices";

const { locale } = useI18n();
const localePath = useLocalePath();
const { filter } = useFilter();
const { current, loadCurrent } = useNotices();

watch(
  () => filter.value.set,
  (set) => {
    if (set) loadCurrent().catch(() => {});
  },
  { immediate: true },
);

const shown = computed(() => noticesForSet(current.value ?? [], filter.value.set));
</script>

<template>
  <aside
    v-if="shown.length > 0"
    data-testid="notice-box"
    class="shrink-0 border-b bg-muted/40 px-3 py-2 text-sm"
    :aria-label="$t('eventRules.title')"
  >
    <div v-for="notice in shown" :key="notice.id">
      <details class="group">
        <summary class="flex cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
          <ScrollText class="size-4 shrink-0" aria-hidden="true" />
          <span class="min-w-0 grow">
            <span class="font-medium">{{ noticeEvent(notice, locale) }}</span>
            · {{ noticeText(notice, locale).title }}
          </span>
          <span class="shrink-0 text-xs text-muted-foreground group-open:hidden">
            {{ $t("eventRules.show") }}
          </span>
          <ChevronRight class="size-4 shrink-0 transition-transform group-open:rotate-90" aria-hidden="true" />
        </summary>

        <div class="mt-2 max-h-[40dvh] overflow-y-auto rounded border bg-background p-3">
          <NoticeText :notice="notice" />
        </div>
      </details>

      <div class="mt-1 flex flex-wrap gap-x-4 pl-6 text-xs text-muted-foreground">
        <a
          :href="officialNoticeUrl(notice)"
          target="_blank"
          rel="noopener"
          class="inline-flex items-center gap-1 underline underline-offset-4"
        >
          {{ $t("Official Site") }} <ExternalLink class="size-3" aria-hidden="true" />
        </a>
        <NuxtLink
          :to="localePath('/event-rules') + `#${noticeAnchor(notice)}`"
          class="underline underline-offset-4"
        >
          {{ $t("eventRules.all") }}
        </NuxtLink>
      </div>
    </div>
  </aside>
</template>
