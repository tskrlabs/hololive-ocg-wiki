<script setup lang="ts">
/**
 * Search the cards. Applies on Enter or the button, not while typing (ADR 0017 D5).
 *
 * It used to search half a second after each pause, and every one of those reads the database.
 * On a phone the results are behind the keyboard until it closes anyway.
 *
 * A set code typed here becomes the set-code **filter** (ADR 0010): `hBP03` as text would also
 * find every card that mentions it.
 */
import { Search } from "lucide-vue-next";

import { matchSetCode } from "~/composables/filter-states";
import type { Locales } from "~/types/card";

const props = defineProps<{ autofocus?: boolean }>();
const emit = defineEmits<{ searched: [] }>();

const filter = useFilter();
const cardQuery = useCardQuery();
const { locale } = useI18n();
const { showResults } = useResults();
const inputId = useId();
const input = ref<HTMLInputElement | null>(null);

const text = ref(filter.filter.value.search);
// Follow a change made elsewhere: a removed filter, a reset.
watch(() => filter.filter.value.search, (value) => { text.value = value; });

const codes = ref<string[]>([]);
watchEffect(async () => {
  const options = await cardQuery.filterOptions(locale.value as Locales);
  codes.value = (options.set_codes ?? []).map((entry) => entry.value);
});

const submit = () => {
  const code = matchSetCode(text.value, codes.value);
  // The draft moves too, or Apply in the filter dialog would undo the search.
  for (const state of [filter.filter.value, filter.draftFilter.value]) {
    state.search = code ? "" : text.value.trim();
    if (code) state.setCode = code;
  }
  if (code) text.value = "";
  input.value?.blur();
  emit("searched");
  showResults();
};

/** The field's own × ends the search at once. */
const onInput = () => {
  if (text.value === "" && filter.filter.value.search) submit();
};

onMounted(() => {
  if (props.autofocus) input.value?.focus();
});
</script>

<template>
  <form class="search" role="search" @submit.prevent="submit">
    <label class="sr-only" :for="inputId">{{ $t("Search cards") }}</label>
    <Search class="size-5 shrink-0" aria-hidden="true" />
    <input
      :id="inputId"
      ref="input"
      v-model="text"
      type="search"
      enterkeyhint="search"
      autocomplete="off"
      :placeholder="$t('Search cards')"
      @input="onInput"
    />
    <button type="submit" class="go">{{ $t("Search") }}</button>
  </form>
</template>

<style scoped>
.search {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  min-height: 48px;
  padding: 0 4px 0 12px;
  border-radius: 14px;
}
.search:focus-within {
  outline: 2px solid var(--foreground);
  outline-offset: -2px;
}
.search input {
  flex: 1;
  min-width: 0;
  height: 44px;
  background: none;
  font-size: 16px;
  outline: 0;
}
.search input::placeholder {
  color: var(--muted-foreground);
  opacity: 1;
}
.go {
  min-height: 44px;
  padding: 0 12px;
  border-radius: 99px;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
}
.go:hover {
  background: var(--accent);
}
/* On a phone the empty field needs the room, and the keyboard has a search key. */
@media (max-width: 767px) {
  .search:has(input:placeholder-shown) .go {
    display: none;
  }
}
</style>
