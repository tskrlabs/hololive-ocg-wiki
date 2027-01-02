<script setup lang="ts">
const { t, locale } = useI18n();
const { siteUrl } = useRuntimeConfig().public;
const { wanted } = useResults();

/**
 * `?set_code=hBP03` (ADR 0010): read on load, followed after, and written back. Here and not in
 * the search field, which is rendered twice: a URL sync running in two places races itself.
 */
const setCodeUrl = useSetCodeUrl();
// Arriving by such a link, the results are what was asked for, and the newest set is above them.
if (setCodeUrl.applyFromUrl()) wanted.value = true;
setCodeUrl.syncToUrl();
setCodeUrl.followUrl();

useSeoMeta({
  title: t("Card List"),
  description: t("nuxtSiteConfig.description"),
  author: "Hololive OCG Wiki Contributors",
  ogTitle: t("Card List"),
  ogDescription: t("nuxtSiteConfig.description"),
  ogType: "website",
  ogUrl: siteUrl,
  ogImage: `${siteUrl}/icon.png`,
  ogSiteName: t("Card List"),
  twitterCard: "summary_large_image",
  twitterTitle: t("Card List"),
  twitterDescription: t("nuxtSiteConfig.description"),
  twitterImage: `${siteUrl}/icon.png`,
});
useHead({ htmlAttrs: { lang: locale.value } });
</script>

<template>
  <div>
    <h1 class="sr-only">{{ $t("Card List") }}</h1>
    <NewestSet />
    <WhatsNewHint />
    <CardResults />
  </div>
</template>
