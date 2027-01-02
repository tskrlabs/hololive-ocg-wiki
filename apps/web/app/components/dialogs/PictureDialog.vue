<script setup lang="ts">
/** The picture of an event rule, large enough to read. */
const dialogs = useDialogs();
const cardImage = useCardImage();
const key = ref("");
watch(
  () => dialogs.current.value,
  (now) => { if (now?.name === "picture") key.value = now.arg ?? ""; },
  { immediate: true },
);
</script>

<template>
  <AppDialog name="picture" :title="$t('eventRules.title')">
    <div class="p-4">
      <img v-if="key" :src="cardImage(key)" alt="" class="mx-auto h-auto max-h-[70dvh] w-auto" />
    </div>
  </AppDialog>
</template>
