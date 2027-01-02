<script setup lang="ts">
/** Ko-fi, on a page someone chose to open. Never a pop-up, and nothing is locked. */
import { ExternalLink, Heart } from "lucide-vue-next";

import { GITHUB_URL, KOFI_URL, useDiscordUrl } from "~/composables/siteLinks";

const { t, locale } = useI18n();
const discord = useDiscordUrl();
useSeoMeta({ title: t("support.title"), description: t("support.text") });
useHead({ htmlAttrs: { lang: locale.value } });
</script>

<template>
  <TextPage :title="$t('support.title')">
    <p>{{ $t("support.text") }}</p>
    <a :href="KOFI_URL" target="_blank" rel="noopener noreferrer" class="btn btn-primary mt-4">
      <Heart aria-hidden="true" />{{ $t("about.supportKofi") }}
    </a>
    <p class="text-[13px] text-muted-foreground">{{ $t("support.opens") }}</p>

    <h2 class="page-h2">{{ $t("support.otherWays") }}</h2>
    <div class="link-grid">
      <a v-if="discord" :href="discord" target="_blank" rel="noopener noreferrer">
        <ExternalLink aria-hidden="true" />{{ $t("support.report") }}
      </a>
      <a :href="GITHUB_URL" target="_blank" rel="noopener noreferrer">
        <ExternalLink aria-hidden="true" />{{ $t("support.code") }}
      </a>
    </div>
  </TextPage>
</template>
