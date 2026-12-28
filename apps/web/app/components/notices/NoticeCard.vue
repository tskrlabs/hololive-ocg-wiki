<script setup lang="ts">
/** One notice on the Event rules page. */
import { ExternalLink } from "lucide-vue-next";

import {
  noticeAnchor,
  noticeDates,
  noticeEvent,
  noticeText,
  officialNoticeUrl,
  type AnyNotice,
} from "~/composables/notices";

const props = defineProps<{ notice: AnyNotice; ended?: boolean }>();
const { locale } = useI18n();
const cardImageUrl = useCardImage();

const text = computed(() => noticeText(props.notice, locale.value));
const event = computed(() => noticeEvent(props.notice, locale.value));
const dates = computed(() => noticeDates(props.notice, locale.value));
</script>

<template>
  <article :id="noticeAnchor(notice)" class="flex scroll-mt-16 flex-col gap-4 rounded-lg border p-4 sm:flex-row">
    <SimpleImage
      :src="cardImageUrl(notice.image_key)"
      :alt="`${event} ${text.title}`"
      class="aspect-[400/559] w-36 shrink-0 self-center sm:self-start"
      :img-attributes="{ class: 'w-full rounded-lg' }"
    />

    <div class="flex min-w-0 grow flex-col gap-3">
      <div>
        <div class="flex flex-wrap items-center gap-2">
          <h3 class="font-semibold">{{ event }}</h3>
          <!-- A word, not only a colour (D4). -->
          <Badge v-if="ended" variant="secondary">{{ $t("eventRules.ended") }}</Badge>
        </div>
        <p class="text-sm">{{ text.title }}</p>
        <p v-if="dates" class="mt-1 text-xs text-muted-foreground">
          {{ $t("eventRules.seen", { dates }) }}
        </p>
      </div>

      <NoticeText :notice="notice" />

      <a
        :href="officialNoticeUrl(notice)"
        target="_blank"
        rel="noopener"
        class="inline-flex items-center gap-1 self-start text-sm underline underline-offset-4"
      >
        {{ $t("Official Site") }} <ExternalLink class="size-3.5" aria-hidden="true" />
      </a>
    </div>
  </article>
</template>
