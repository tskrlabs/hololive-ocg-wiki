<script setup lang="ts">
/** Copies a whole block at once: a skill with its effect, a question with its answer. */
import { Check, Copy } from "lucide-vue-next";

const props = defineProps<{ text: string; label: string }>();
const { copy } = useCopyText();
const done = ref(false);
let timer: ReturnType<typeof setTimeout> | undefined;
const run = async () => {
  done.value = await copy(props.text);
  clearTimeout(timer);
  timer = setTimeout(() => { done.value = false; }, 900);
};
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
  <button
    type="button"
    class="icon-btn text-muted-foreground hover:text-foreground"
    :aria-label="`${$t('card.copy')}: ${label}`"
    data-copy-block
    @click="run"
  >
    <component :is="done ? Check : Copy" class="size-[18px]!" aria-hidden="true" />
  </button>
</template>
