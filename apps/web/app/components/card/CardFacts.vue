<script setup lang="ts">
/** The card's facts, each one a tap away from the clipboard. */
import { ExternalLink, Search } from "lucide-vue-next";

import { COLOR_PAIRS } from "@holo/schema/enums";
import { officialCardUrl } from "~/composables/siteLinks";
import { USABLE_PREFIX } from "~/composables/notices";
import type { Card } from "~/types/card";

const props = defineProps<{ card: Card }>();

const { t, locale } = useI18n();
const { getTranslatedText } = useTranslation();
const icon = useGameIcon();
const localePath = useLocalePath();
const filter = useFilter();
const { showResults } = useResults();
const { enabled: showOriginal } = useShowOriginal();

/** "Blue-Red" and not "Blue, Red": the game has a name for each pair (ADR 0013). */
const colors = computed(() => {
  const codes = props.card.color_codes?.length ? props.card.color_codes : ["null" as const];
  const pair = codes.length === 2 ? COLOR_PAIRS[codes.join(",")] : undefined;
  return {
    codes,
    text: pair ? t(`colors.${pair}`) : codes.map((code) => t(`colors.${code}`)).join(", "),
  };
});
const baton = computed(() => {
  const codes = props.card.baton_touch_types ?? [];
  return { codes, text: codes.map((code) => t(`colors.${code}`)).join(", ") };
});
const tags = computed(() =>
  (props.card.tags ?? []).map((tag, i) => ({
    text: getTranslatedText("tags", tag, tag),
    original: props.card.original?.tags?.[i],
    /** The API's own name for it: the Japanese, without the `#`. */
    value: (props.card.original?.tags?.[i] ?? tag).replace(/^#/, ""),
  })),
);

const products = computed(() =>
  (props.card.card_sets ?? []).filter((set) => !set.startsWith(USABLE_PREFIX)),
);
const events = computed(() =>
  (props.card.card_sets ?? [])
    .filter((set) => set.startsWith(USABLE_PREFIX))
    .map((set) => getTranslatedText("sets", set, set.slice(USABLE_PREFIX.length))),
);
const SHOWN = 3;

/** Every card with this tag, and only that filter: this is a new question. */
const showTag = (value: string) => {
  filter.clear(undefined, true);
  filter.filter.value.tag = value;
  filter.draftFilter.value.tag = value;
  showResults();
};
</script>

<template>
  <dl class="facts">
    <div>
      <dt>{{ $t("fields.cardType") }}</dt>
      <dd><CopyText :text="$t(`cardTypes.${card.card_type_code}`)" /></dd>
    </div>
    <div>
      <dt>{{ $t("fields.color") }}</dt>
      <dd>
        <CopyText :text="colors.text">
          <img
            v-for="code in colors.codes"
            :key="code"
            class="game-icon"
            :src="icon.color(code)"
            width="20"
            height="20"
            alt=""
          />{{ colors.text }}
        </CopyText>
      </dd>
    </div>
    <div v-if="card.bloom_level_code">
      <dt>{{ $t("fields.bloomLevel") }}</dt>
      <dd><CopyText :text="$t(`bloomLevel.${card.bloom_level_code}`)" /></dd>
    </div>
    <div v-if="card.hp">
      <dt>{{ $t("fields.hp") }}</dt>
      <dd><CopyText :text="String(card.hp)" /></dd>
    </div>
    <div v-if="card.life">
      <dt>{{ $t("fields.life") }}</dt>
      <dd><CopyText :text="String(card.life)" /></dd>
    </div>
    <div v-if="baton.codes.length">
      <dt>{{ $t("fields.batonTouchCount") }}</dt>
      <dd>
        <CopyText :text="baton.text">
          <img
            v-for="(code, i) in baton.codes"
            :key="i"
            class="game-icon"
            :src="icon.artCost(code)"
            width="22"
            height="22"
            alt=""
          /><span class="sr-only">{{ baton.text }}</span>
        </CopyText>
      </dd>
    </div>
    <div v-if="card.illustrator">
      <dt>{{ $t("fields.illustrator") }}</dt>
      <dd lang="ja"><CopyText :text="card.illustrator" /></dd>
    </div>
    <div>
      <dt>{{ $t("card.officialId") }}</dt>
      <dd class="flex items-center">
        <CopyText :text="card.id" />
        <a
          :href="officialCardUrl(card.id)"
          target="_blank"
          rel="noopener noreferrer"
          class="icon-btn"
          :aria-label="$t('Official Site')"
          :title="$t('Official Site')"
        >
          <ExternalLink class="size-[18px]!" aria-hidden="true" />
        </a>
      </dd>
    </div>

    <div v-if="tags.length" class="full">
      <dt>{{ $t("fields.tags") }}</dt>
      <dd class="flex flex-wrap gap-1.5 py-1">
        <span v-for="tag in tags" :key="tag.value" class="tag">
          <CopyText :text="tag.text" />
          <CopyText
            v-if="showOriginal && locale !== 'ja' && tag.original && tag.original !== tag.text"
            :text="tag.original"
            lang="ja"
            class="original"
          />
          <button
            type="button"
            :aria-label="`${$t('card.allWithTag')}: ${tag.text}`"
            @click="showTag(tag.value)"
          >
            <Search class="size-[18px]" aria-hidden="true" />
          </button>
        </span>
      </dd>
    </div>

    <div v-if="products.length" class="full">
      <dt>{{ $t("fields.set") }}</dt>
      <dd>
        <p v-for="set in products.slice(0, SHOWN)" :key="set">
          <CopyText :text="getTranslatedText('sets', set, set)" />
        </p>
        <details v-if="products.length > SHOWN">
          <summary class="summary">
            {{ $t("status.source.more", { count: products.length - SHOWN }) }}
          </summary>
          <p v-for="set in products.slice(SHOWN)" :key="set">
            <CopyText :text="getTranslatedText('sets', set, set)" />
          </p>
        </details>
      </dd>
    </div>
    <div v-if="events.length" class="full">
      <dt>{{ $t("eventRules.title") }}</dt>
      <dd>
        <NuxtLink
          v-for="event in events"
          :key="event"
          :to="localePath('/event-rules')"
          class="text-link inline-flex min-h-11 items-center"
        >
          {{ event }}
        </NuxtLink>
      </dd>
    </div>
  </dl>
</template>

<style scoped>
.facts {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 6px 20px;
  padding: 14px 18px;
  border-radius: 16px;
  background: var(--card);
}
.facts > div {
  min-width: 0;
}
.full {
  grid-column: 1 / -1;
}
dt {
  color: var(--muted-foreground);
  font-size: 12.5px;
}
dd {
  font-weight: 700;
  overflow-wrap: anywhere;
}
dd :deep(.copy) {
  display: inline-flex;
  align-items: center;
  min-width: 44px;
  min-height: 44px;
}
.game-icon {
  display: inline-block;
  margin-right: 0.3em;
  object-fit: contain;
}
.tag {
  display: inline-flex;
  align-items: stretch;
  overflow: hidden;
  border: 1px solid var(--border-strong);
  border-radius: 12px;
}
.tag :deep(.copy) {
  padding: 3px 4px 3px 12px;
  border-radius: 0;
}
.tag :deep(.original) {
  padding-left: 4px;
  color: var(--muted-foreground);
  font-size: 12px;
  font-weight: 500;
}
.tag > button {
  display: grid;
  place-items: center;
  width: 44px;
  color: var(--muted-foreground);
}
.tag > button:hover {
  background: var(--accent);
  color: var(--foreground);
}
@media (max-width: 767px) {
  .facts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
