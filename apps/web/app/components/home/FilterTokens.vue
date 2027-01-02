<script setup lang="ts">
/** The filters in force, each with its own way out, above the results they explain. */
import { X } from "lucide-vue-next";

import type { FilterSection } from "~/composables/filter-states";
import type { Locales } from "~/types/card";
import type { FilterOptionsResponse } from "~/types/filter";

const { t, locale } = useI18n();
const filter = useFilter();
const cardQuery = useCardQuery();
const { getTranslatedText } = useTranslation();

const options = ref<FilterOptionsResponse | null>(null);
watchEffect(async () => {
  options.value = await cardQuery.filterOptions(locale.value as Locales);
});
const labelIn = (group: "names" | "tags" | "sets", value: string) =>
  getTranslatedText(
    group,
    value,
    options.value?.[group].find((option) => option.value === value)?.label ?? value,
  );

interface Token {
  section: FilterSection;
  key?: string;
  label: string;
}
const tokens = computed<Token[]>(() => {
  const now = filter.filter.value;
  const out: Token[] = [];
  if (now.search) out.push({ section: "search", label: `“${now.search}”` });
  if (now.setCode) out.push({ section: "setCode", label: now.setCode });
  if (now.name) out.push({ section: "name", label: labelIn("names", now.name) });
  if (now.tag) out.push({ section: "tag", label: labelIn("tags", now.tag) });
  if (now.set) out.push({ section: "set", label: labelIn("sets", now.set) });
  for (const section of ["colors", "cardTypes", "rarity", "bloomLevel"] as const) {
    for (const [key, on] of Object.entries(now[section])) {
      if (on) out.push({ section, key, label: t(`${section}.${key}`) });
    }
  }
  return out;
});

const remove = ({ section, key }: Token) => {
  for (const state of [filter.filter.value, filter.draftFilter.value]) {
    if (key === undefined) (state[section] as string) = "";
    else (state[section] as Record<string, boolean>)[key] = false;
  }
};
</script>

<template>
  <div v-if="tokens.length" class="flex flex-wrap gap-1.5" data-tokens>
    <button
      v-for="token in tokens"
      :key="`${token.section}-${token.key ?? ''}`"
      type="button"
      class="token"
      :aria-label="`${$t('filter.remove')}: ${token.label}`"
      @click="remove(token)"
    >
      {{ token.label }}<X class="size-4" aria-hidden="true" />
    </button>
  </div>
</template>

<style scoped>
.token {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 4px 14px;
  border: 1px solid var(--foreground);
  border-radius: 99px;
  background: var(--card);
  font-size: 13px;
  font-weight: 600;
  overflow-wrap: anywhere;
  text-align: left;
}
</style>
