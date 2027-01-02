<script setup lang="ts">
/** News about the cards, and news about the site. Two pages with one way between them. */
defineProps<{ page: "status" | "changelog" }>();
const localePath = useLocalePath();
</script>

<template>
  <nav class="mt-4 mb-1 flex gap-1.5">
    <NuxtLink :to="localePath('/status')" replace class="chip" :aria-current="page === 'status' ? 'page' : undefined">
      {{ $t("status.tabCards") }}
    </NuxtLink>
    <NuxtLink :to="localePath('/changelog')" replace class="chip" :aria-current="page === 'changelog' ? 'page' : undefined">
      {{ $t("status.tabSite") }}
    </NuxtLink>
  </nav>
</template>
