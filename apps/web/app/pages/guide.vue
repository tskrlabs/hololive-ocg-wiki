<script setup lang="ts">
/**
 * How to use the site, for players (ADR 0017 D8).
 *
 * The pictures are the site itself in the reader's language, made by `scripts/guide-pictures.mjs`.
 * Make them again when a screen they show changes.
 */
import { useDiscordUrl } from "~/composables/siteLinks";

const { t, locale } = useI18n();
const localePath = useLocalePath();
const dialogs = useDialogs();
const discord = useDiscordUrl();
const { featured } = useLook();
const { siteUrl } = useRuntimeConfig().public;

useSeoMeta({
  title: t("guide.title"),
  description: t("guide.description"),
  ogTitle: t("guide.title"),
  ogDescription: t("guide.description"),
  ogType: "article",
  ogUrl: `${siteUrl}/${locale.value}/guide`,
});
useHead({ htmlAttrs: { lang: locale.value } });

const picture = (name: string) => `/guide/${locale.value}/${name}.webp`;
/** A rare card from the newest set, where the foil shows. */
const sampleCard = computed(() => featured.value?.row[0] ?? "hBP01/hBP01-006_SEC");

interface Part {
  key: string;
  picture?: string;
  /** Said after the text, on a line of its own. */
  more?: string;
  link?: { to: string; label: string };
}
const parts = computed<Part[]>(() => [
  { key: "old", picture: "decks", link: { to: "/decks", label: "guide.old.link" } },
  { key: "find", picture: "filters", link: { to: "/", label: "guide.find.link" } },
  { key: "card", picture: "card", link: { to: `/card/${sampleCard.value}`, label: "guide.card.link" } },
  {
    key: "build",
    picture: "build",
    more: "guide.build.limits",
    link: { to: "/deck", label: "guide.build.link" },
  },
  { key: "hand", picture: "hand" },
  { key: "share", picture: "share" },
  { key: "backup", link: { to: "/decks", label: "guide.old.link" } },
]);
</script>

<template>
  <TextPage :title="$t('guide.title')">
    <p class="text-[17px]">{{ $t("guide.intro") }}</p>

    <section v-for="part in parts" :key="part.key" class="part" :class="{ plain: !part.picture }">
      <img
        v-if="part.picture"
        :src="picture(part.picture)"
        width="390"
        height="640"
        alt=""
        loading="lazy"
      />
      <div>
        <h2 class="page-h2 mt-0!">{{ $t(`guide.${part.key}.title`) }}</h2>
        <p>{{ $t(`guide.${part.key}.text`) }}</p>
        <p v-if="part.more">{{ $t(part.more) }}</p>
        <NuxtLink v-if="part.link" :to="localePath(part.link.to)" class="btn mt-3">
          {{ $t(part.link.label) }}
        </NuxtLink>
      </div>
    </section>

    <section class="part plain">
      <div>
        <h2 class="page-h2 mt-0!">{{ $t("guide.calm.title") }}</h2>
        <p>{{ $t("guide.calm.text") }}</p>
        <button type="button" class="btn mt-3" @click="dialogs.open('display')">
          {{ $t("guide.calm.link") }}
        </button>
      </div>
    </section>
    <section class="part plain">
      <div>
        <h2 class="page-h2 mt-0!">{{ $t("guide.help.title") }}</h2>
        <p>{{ $t("guide.help.text") }}</p>
        <a
          v-if="discord"
          :href="discord"
          target="_blank"
          rel="noopener noreferrer"
          class="btn mt-3"
        >
          <IconDiscord class="size-5" />{{ $t("Join the Discord server") }}
        </a>
      </div>
    </section>
  </TextPage>
</template>

<style scoped>
.part {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  align-items: center;
  gap: 28px;
  padding: 26px 0;
  border-top: 1px solid var(--border);
}
.part:first-of-type {
  margin-top: 20px;
}
.part.plain {
  grid-template-columns: 1fr;
}
.part > img {
  width: 100%;
  height: auto;
  border: 1px solid var(--border);
  border-radius: 20px;
}
@media (max-width: 767px) {
  .part {
    grid-template-columns: 1fr;
    gap: 16px;
  }
  .part > img {
    width: min(260px, 70vw);
  }
}
</style>
