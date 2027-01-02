<script setup lang="ts">
const { locale } = useI18n();
const route = useRoute();
const { siteUrl } = useRuntimeConfig().public;

useHead({
  htmlAttrs: { lang: locale },
  link: [
    // The canonical origin comes from config, not a literal. v1 hardcoded
    // `hololive-ocg-wiki.lichingchester.dev` here and in four other files, which is why
    // changing domains is a chore at all (nuxt.config.ts, SITE_URL).
    { rel: "canonical", href: () => `${siteUrl}${route.path}` },
  ],
});
</script>

<template>
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
  <SiteDialogs />
  <SiteToast />
  <CardFontWarmup />
</template>
