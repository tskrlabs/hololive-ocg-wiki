<script setup lang="ts">
/** One official rules notice: its picture, the translation, and the Japanese that counts. */
import { ExternalLink } from "lucide-vue-next";

import {
  noticeAnchor,
  noticeDates,
  noticeEvent,
  noticeText,
  officialNoticeUrl,
  type AnyNotice,
} from "~/composables/notices";

const props = defineProps<{ notice: AnyNotice; current?: boolean; open?: boolean }>();
const { locale } = useI18n();
const cardImage = useCardImage();
const dialogs = useDialogs();
const filter = useFilter();
const { showResults } = useResults();

const text = computed(() => noticeText(props.notice, locale.value));
const original = computed(() => props.notice.translations.ja?.body ?? "");
const event = computed(() => noticeEvent(props.notice, locale.value));
const dates = computed(() => noticeDates(props.notice, locale.value));
const translated = computed(() => locale.value !== "ja" && !!props.notice.translations[locale.value as "en"]?.body);

const showCards = () => {
  const set = props.notice.card_sets?.[0];
  if (!set) return;
  filter.clear(undefined, true);
  filter.filter.value.set = set;
  filter.draftFilter.value.set = set;
  showResults();
};
const heading = computed(() => `${event.value} ${text.value.title}`.trim());
</script>

<template>
  <article :id="noticeAnchor(notice)" class="rule">
    <button
      type="button"
      :aria-label="$t('eventRules.enlarge')"
      @click="dialogs.open('picture', notice.image_key)"
    >
      <img :src="cardImage(notice.image_key)" :alt="heading" width="520" loading="lazy" />
    </button>
    <div>
      <span class="state" :class="{ 'state-on': current }">
        {{ current ? $t("eventRules.current") : $t("eventRules.ended") }}
      </span>
      <h3 class="page-h3 mt-1.5">{{ event }}</h3>
      <p class="mt-0!">{{ text.title }}</p>
      <p v-if="dates" class="mt-1! text-[13px] text-muted-foreground">
        {{ $t("eventRules.seen", { dates }) }}
      </p>
      <div class="mt-2 flex flex-wrap gap-2">
        <button v-if="current && notice.card_sets?.length" type="button" class="btn" @click="showCards">
          {{ $t("eventRules.showCards") }}
        </button>
        <a :href="officialNoticeUrl(notice)" target="_blank" rel="noopener noreferrer" class="btn">
          {{ $t("Official Site") }}<ExternalLink aria-hidden="true" />
        </a>
      </div>
    </div>
    <details class="body" :open="open">
      <summary class="summary">{{ $t("eventRules.show") }}</summary>
      <p v-if="locale !== 'ja' && !translated" class="text-muted-foreground">
        {{ $t("eventRules.untranslated") }}
      </p>
      <div class="both">
        <div v-if="translated">
          <h4>{{ $t("eventRules.translation") }}</h4>
          <CopyText tag="p" :text="text.body ?? ''" class="whitespace-pre-line" />
        </div>
        <div lang="ja">
          <h4>{{ $t("eventRules.original") }}</h4>
          <CopyText tag="p" :text="original" class="whitespace-pre-line" />
        </div>
      </div>
    </details>
  </article>
</template>

<style scoped>
.rule {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr);
  gap: 8px 24px;
  padding: 18px;
  border-radius: 18px;
  background: var(--card);
}
.rule img {
  width: 100%;
  height: auto;
  border-radius: 10px;
}
.body {
  grid-column: 1 / -1;
}
.both {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr));
  gap: 20px;
}
h4 {
  color: var(--muted-foreground);
  font-size: 13px;
  font-weight: 700;
}
@media (max-width: 767px) {
  .rule {
    grid-template-columns: 96px minmax(0, 1fr);
    gap: 8px 14px;
    padding: 14px;
  }
}
</style>
