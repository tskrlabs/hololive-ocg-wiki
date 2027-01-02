<script setup lang="ts">
/**
 * One of a long list, with a search box: a name, a tag, a set. There are 302 names, so a plain
 * list would be no help.
 */
import { ChevronDown } from "lucide-vue-next";

import type { FilterOption } from "~/types/filter";

const props = defineProps<{ options: FilterOption[]; label: string; placeholder: string }>();
const model = defineModel<string>({ required: true });
const open = ref(false);

const shown = computed(
  () => props.options.find((option) => option.value === model.value)?.label ?? model.value,
);
const choose = (value: string) => {
  model.value = value;
  open.value = false;
};
</script>

<template>
  <Popover v-model:open="open">
    <PopoverTrigger as-child>
      <button type="button" class="field pick" :aria-label="`${label}: ${shown || $t('filter.any')}`">
        <span class="truncate" :class="{ 'text-muted-foreground': !model }">
          {{ shown || $t("filter.any") }}
        </span>
        <ChevronDown class="size-4 shrink-0" aria-hidden="true" />
      </button>
    </PopoverTrigger>
    <PopoverContent class="z-[60] w-(--reka-popover-trigger-width) min-w-60 p-0" align="start">
      <Command :model-value="model">
        <CommandInput :placeholder="placeholder" />
        <CommandList>
          <CommandEmpty>{{ $t("No results found.") }}</CommandEmpty>
          <CommandGroup>
            <CommandItem value="" class="min-h-11" @select="choose('')">
              {{ $t("filter.any") }}
            </CommandItem>
            <CommandItem
              v-for="option in options"
              :key="option.value"
              :value="option.value"
              class="min-h-11"
              @select="choose(option.value)"
            >
              {{ option.label }}
            </CommandItem>
          </CommandGroup>
        </CommandList>
      </Command>
    </PopoverContent>
  </Popover>
</template>

<style scoped>
.pick {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  text-align: left;
}
</style>
