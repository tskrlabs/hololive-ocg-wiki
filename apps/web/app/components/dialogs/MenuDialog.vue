<script setup lang="ts">
import {
  BookOpen,
  Heart,
  Info,
  Languages,
  Layers,
  List,
  Newspaper,
  Scale,
  SlidersHorizontal,
} from "lucide-vue-next";

import { GITHUB_URL, useDiscordUrl } from "~/composables/siteLinks";

const localePath = useLocalePath();
const dialogs = useDialogs();
const { go } = usePageNav();
const discord = useDiscordUrl();

const pages = [
  [
    { to: "/guide", icon: BookOpen, label: "guide.title" },
    { to: "/event-rules", icon: Scale, label: "eventRules.title" },
    { to: "/decks", icon: Layers, label: "deck.myDecks" },
    { to: "/status", icon: Newspaper, label: "status.title" },
    { to: "/changelog", icon: List, label: "changelog.title" },
  ],
  [{ to: "/about", icon: Info, label: "About this site" }],
];
const open = (event: MouseEvent, path: string) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  go(path);
};
</script>

<template>
  <AppDialog name="menu" :title="$t('More')">
    <nav class="menu-list">
      <a
        v-for="page in pages[0]"
        :key="page.to"
        :href="localePath(page.to)"
        @click="open($event, localePath(page.to))"
      >
        <component :is="page.icon" aria-hidden="true" />{{ $t(page.label) }}
      </a>
      <hr />
      <button type="button" @click="dialogs.open('display')">
        <SlidersHorizontal aria-hidden="true" />{{ $t("display.title") }}
      </button>
      <button type="button" @click="dialogs.open('language')">
        <Languages aria-hidden="true" />{{ $t("Change language") }}
      </button>
      <hr />
      <a
        v-for="page in pages[1]"
        :key="page.to"
        :href="localePath(page.to)"
        @click="open($event, localePath(page.to))"
      >
        <component :is="page.icon" aria-hidden="true" />{{ $t(page.label) }}
      </a>
      <a v-if="discord" :href="discord" target="_blank" rel="noopener noreferrer">
        <IconDiscord class="size-5" />{{ $t("Join the Discord server") }}
      </a>
      <a :href="GITHUB_URL" target="_blank" rel="noopener noreferrer">
        <IconGithub class="size-5" />{{ $t("Source code on GitHub") }}
      </a>
      <a :href="localePath('/support')" @click="open($event, localePath('/support'))">
        <Heart aria-hidden="true" />{{ $t("about.supportKofi") }}
      </a>
    </nav>
  </AppDialog>
</template>
