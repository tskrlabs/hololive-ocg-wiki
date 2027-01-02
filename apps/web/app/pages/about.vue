<script setup lang="ts">
/**
 * What this site is, who made it, and what it does with your data (ADR 0009 D27).
 *
 * **A page, not the dialog it replaces.** `AppInfoButton` rendered the same editorial copy
 * inside a `Dialog` opened from the overflow menu, which meant the site's only statement
 * about itself had no URL: nothing to link from a social profile, nothing to point an
 * external service at for a privacy policy, and nothing for Phase 7 to index. A dialog is
 * the right container for a passing glance and the wrong one for a document.
 *
 * **`/api/info` stays the source of the editorial paragraphs and the disclaimer** (D11) —
 * the Worker streaming `content/info.json` out of R2. Keeping it means the prose is still
 * editable by publishing an artifact rather than by shipping a build, and the Python
 * publish path and its smoke test keep the consumer they were written for. What is *new*
 * here — the lab, the maker links, the privacy section — is page-local, because it changes
 * when the code changes.
 *
 * **The card count comes from `/api/status`**, not from the prose. v1 embedded
 * "Our database has 2448 cards (June 19, 2026)" as editorial text, hand-updated and
 * therefore permanently wrong; `status.json` carries `counts.total` and `generated_at`,
 * written by the seeder against the database itself.
 *
 * Neither fetch is fatal. A missing artifact drops its own section and leaves the rest
 * standing — an unpublished `info.json` must not take out the privacy policy, which is the
 * one thing on this page that exists for legal reasons rather than editorial ones.
 */
import { ExternalLink, Heart, Mail, Newspaper } from "lucide-vue-next";

import { GITHUB_URL, OFFICIAL_CARD_LIST, useDiscordUrl } from "~/composables/siteLinks";

const { t, locale } = useI18n();
const localePath = useLocalePath();
const { siteUrl } = useRuntimeConfig().public;

useSeoMeta({
  title: t("about.title"),
  description: t("about.description"),
  ogTitle: t("about.title"),
  ogDescription: t("about.description"),
  ogType: "website",
  ogUrl: `${siteUrl}/${locale.value}/about`,
});

useHead({
  htmlAttrs: { lang: locale.value },
});

const discord = useDiscordUrl();

/** From `/api/info`, which can be corrected without a release. */
const { data: info } = await useAsyncData<{ disclaimer?: string }>(
  "info",
  () => $fetch<{ disclaimer?: string }>("/api/info"),
  { default: () => ({}) },
);

const CONTACT_EMAIL = "tskrlabs.info@lichingchester.dev";
</script>

<template>
  <TextPage :title="$t('About this site')">
    <p>{{ $t("about.description") }} {{ $t("about.free") }}</p>

    <h2 class="page-h2">{{ $t("about.cardsHeading") }}</h2>
    <p class="mt-0!">{{ $t("about.cardsText") }}</p>
    <div class="link-grid">
      <a :href="OFFICIAL_CARD_LIST" target="_blank" rel="noopener noreferrer">
        <ExternalLink aria-hidden="true" />{{ $t("status.officialList") }}
      </a>
      <NuxtLink :to="localePath('/status')">
        <Newspaper aria-hidden="true" />{{ $t("status.title") }}
      </NuxtLink>
    </div>

    <h2 class="page-h2">{{ $t("about.mistakeHeading") }}</h2>
    <p class="mt-0!">{{ $t("about.mistakeText") }}</p>
    <div class="link-grid">
      <a v-if="discord" :href="discord" target="_blank" rel="noopener noreferrer">
        <IconDiscord class="size-5" />Discord
      </a>
      <a :href="GITHUB_URL" target="_blank" rel="noopener noreferrer">
        <IconGithub class="size-5" />GitHub
      </a>
    </div>

    <h2 class="page-h2">{{ $t("about.madeBy") }}</h2>
    <p class="mt-0!">tskr/labs. {{ $t("about.labBlurb") }} {{ $t("about.contactBlurb") }}</p>
    <div class="link-grid">
      <a href="https://tskrlabs.com/" target="_blank" rel="noopener noreferrer">
        <ExternalLink aria-hidden="true" />tskrlabs.com
      </a>
      <a href="https://lichingchester.dev/" target="_blank" rel="noopener noreferrer">
        <ExternalLink aria-hidden="true" />lichingchester.dev
      </a>
      <a href="https://www.instagram.com/lichingchester/" target="_blank" rel="noopener noreferrer">
        <ExternalLink aria-hidden="true" />Instagram
      </a>
      <a :href="`mailto:${CONTACT_EMAIL}`"><Mail aria-hidden="true" />{{ CONTACT_EMAIL }}</a>
      <NuxtLink :to="localePath('/support')">
        <Heart aria-hidden="true" />{{ $t("about.supportKofi") }}
      </NuxtLink>
    </div>

    <h2 class="page-h2">{{ $t("about.privacy") }}</h2>
    <p v-if="locale !== 'en'" class="mt-0! text-[13px] text-muted-foreground italic">
      {{ $t("about.englishOnlyNote") }}
    </p>
    <!-- English in every language: what is promised here has to stay exact (ADR 0011). -->
    <div lang="en">
      <p>
        This site has no accounts and no sign-in, and asks you for nothing. There is no
        advertising here, and nothing collected is sold or shared with anyone.
      </p>
      <p>
        <strong>Your decks stay in your browser.</strong>
        Decks, and your display preferences, are saved in this browser's local storage and are
        never sent to a server. Clearing your browser data deletes them, and they do not follow
        you to another device; a backup file from My Decks does. A deck you choose to share is
        encoded into the link itself, so sharing that link is what publishes it, and nothing is
        stored on our side when you do. The picture of a deck is drawn in your browser.
      </p>
      <p>
        <strong>Analytics.</strong>
        We use Google Analytics to count visits and see which pages get read, which is how we
        decide what to work on.
        <strong>It sets a cookie and gives your browser a persistent identifier</strong>, so we
        can tell roughly how many people visit, whether a visit is a returning one, roughly from
        where, and on what kind of browser, never who you are, and we ask you for nothing.
        Advertising signals are switched off, so nothing here is used for ad targeting. You can
        block it with any content blocker, or with your browser's
        <a
          class="text-link"
          href="https://support.google.com/analytics/answer/181881"
          target="_blank"
          rel="noopener noreferrer"
        >opt-out</a>, and everything on the site keeps working.
      </p>
      <p>
        <strong>Things loaded from elsewhere.</strong>
        Typefaces are served from this site, not from Google: they are downloaded when the site is
        built, so your browser never asks Google for them. Card images come from our own CDN,
        which sees your IP address, as any web request does.
      </p>
      <p>
        Questions about any of this, or want something removed? Email
        <a class="text-link" :href="`mailto:${CONTACT_EMAIL}`">{{ CONTACT_EMAIL }}</a>.
      </p>
    </div>

    <template v-if="info?.disclaimer">
      <h2 class="page-h2">{{ $t("about.disclaimer") }}</h2>
      <!-- Our own committed text, with one link in it. -->
      <p class="disclaimer mt-0! text-[13px]" lang="en" v-html="info.disclaimer" />
    </template>
  </TextPage>
</template>
