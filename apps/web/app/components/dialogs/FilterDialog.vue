<script setup lang="ts">
/**
 * All filters, as a draft that counts after Apply (ADR 0009 D16).
 *
 * Instant filtering was measured at 265% of the free database reads. Closing without Apply
 * forgets the draft: it used to stay, and the next time the dialog opened it held choices the
 * list did not show.
 */
import { RotateCcw } from "lucide-vue-next";

import { FILTERABLE_COLORS, type FilterSection } from "~/composables/filter-states";
import type { Locales } from "~/types/card";
import type { FilterOption, FilterOptionsResponse } from "~/types/filter";

const { t, locale } = useI18n();
const filter = useFilter();
const cardQuery = useCardQuery();
const dialogs = useDialogs();
const { showResults } = useResults();
const { getTranslatedText } = useTranslation();
const icon = useGameIcon();

const draft = filter.draftFilter;
const pending = filter.pending;

const options = ref<FilterOptionsResponse>({ names: [], tags: [], sets: [], set_codes: [] });
const load = async () => {
  options.value = await cardQuery.filterOptions(locale.value as Locales);
};
watch(locale, load, { immediate: true });

const label = (group: string) => (option: FilterOption): FilterOption => ({
  value: option.value,
  label: getTranslatedText(group, option.value, option.label),
});
const names = computed(() => options.value.names.map(label("names")));
const tags = computed(() => options.value.tags.map(label("tags")));
const sets = computed(() => options.value.sets.map(label("sets")));
/** Newest first: that is the one people look for. */
const setCodes = computed(() => [...(options.value.set_codes ?? [])].reverse());

type FlagSection = "colors" | "cardTypes" | "rarity" | "bloomLevel";
const keys = (section: FlagSection): string[] =>
  section === "colors" ? [...FILTERABLE_COLORS] : Object.keys(draft.value[section]);
const flag = (section: FlagSection, key: string): boolean =>
  (draft.value[section] as Record<string, boolean>)[key] ?? false;
const toggle = (section: FlagSection, key: string) => {
  (draft.value[section] as Record<string, boolean>)[key] = !flag(section, key);
};

const groups: { section: FlagSection; name: string }[][] = [
  [
    { section: "colors", name: "fields.color" },
    { section: "bloomLevel", name: "fields.bloomLevel" },
  ],
  [{ section: "cardTypes", name: "fields.cardType" }],
  [{ section: "rarity", name: "fields.rarity" }],
];
const picks = computed(() => [
  { section: "setCode" as const, name: "fields.setCode", hint: "Change set code", options: setCodes.value },
  { section: "tag" as const, name: "fields.tags", hint: "Change tag", options: tags.value },
  { section: "name" as const, name: "fields.name", hint: "Change name", options: names.value },
  { section: "set" as const, name: "fields.set", hint: "Change set", options: sets.value },
]);

const clear = (section: FilterSection) => filter.clear(section);
const apply = () => {
  filter.applyFilters();
  dialogs.closeThen(showResults);
};
const reset = () => {
  filter.clear(undefined, true);
  dialogs.closeThen(showResults);
};

const open = computed(() => dialogs.current.value?.name === "filters");
watch(open, () => filter.initializeDraftFilters());
</script>

<template>
  <AppDialog name="filters" :title="$t('Filter')" place="bottom" wide>
    <div v-if="cardQuery.optionsError.value" class="panel mx-5 mt-4 border border-border-strong">
      <p class="font-semibold">{{ $t("errors.filterOptions.title") }}</p>
      <p class="text-muted-foreground">{{ $t("errors.filterOptions.detail") }}</p>
      <button type="button" class="btn mt-2" @click="load">{{ $t("errors.retry") }}</button>
    </div>

    <div class="facets">
      <div v-for="(column, i) in groups" :key="i">
        <fieldset v-for="group in column" :key="group.section">
          <legend>
            {{ $t(group.name) }}
            <template v-if="pending.has(group.section)">
              <em>{{ $t("filter.modified") }}</em>
            </template>
          </legend>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="key in keys(group.section)"
              :key="key"
              type="button"
              class="chip"
              :aria-pressed="flag(group.section, key)"
              @click="toggle(group.section, key)"
            >
              <img
                v-if="group.section === 'colors'"
                :src="icon.color(key)"
                width="18"
                height="18"
                alt=""
              />
              {{ $t(`${group.section}.${key}`) }}
            </button>
          </div>
        </fieldset>
      </div>

      <div>
        <fieldset v-for="pick in picks" :key="pick.section">
          <legend>
            {{ $t(pick.name) }}
            <em v-if="pending.has(pick.section)">{{ $t("filter.modified") }}</em>
          </legend>
          <div class="flex gap-1">
            <FilterPick
              v-model="draft[pick.section]"
              :options="pick.options"
              :label="$t(pick.name)"
              :placeholder="t(pick.hint)"
            />
            <button
              v-if="draft[pick.section]"
              type="button"
              class="icon-btn"
              :aria-label="$t('filter.clearGroup', { group: $t(pick.name) })"
              @click="clear(pick.section)"
            >
              <RotateCcw aria-hidden="true" />
            </button>
          </div>
        </fieldset>
      </div>
    </div>

    <template #footer>
      <button type="button" class="btn" @click="reset">{{ $t("Reset") }}</button>
      <button
        type="button"
        class="btn btn-primary flex-1"
        :disabled="pending.size === 0"
        data-apply
        @click="apply"
      >
        {{ pending.size ? `${$t("Apply Filters")} (${pending.size})` : $t("No Changes") }}
      </button>
    </template>
  </AppDialog>
</template>

<style scoped>
.facets {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 22px 32px;
  padding: 16px 20px;
}
.facets > div {
  display: grid;
  align-content: start;
  gap: 20px;
  min-width: 0;
}
legend {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 700;
}
legend > em {
  padding: 0 6px;
  border: 1px solid currentColor;
  border-radius: 99px;
  font-size: 11px;
  font-style: normal;
}
@media (max-width: 1000px) {
  .facets { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 767px) {
  .facets { grid-template-columns: 1fr; }
}
</style>
