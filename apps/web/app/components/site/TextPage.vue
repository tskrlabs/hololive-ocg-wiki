<script setup lang="ts">
/** A page of words: a title, a way out, and nothing that moves. */
defineProps<{ title: string }>();
const { shine } = useLight();
const { featured, tintOf } = useLook();
watch(
  () => featured.value?.row[0],
  (key) => { if (key) shine(tintOf(key)); },
  { immediate: true },
);
</script>

<template>
  <div class="page">
    <PageClose />
    <div class="page-text">
      <h1 class="page-title">{{ title }}</h1>
      <slot />
    </div>
  </div>
</template>
