<script setup lang="ts">
/** Seven languages, by their own names. Switches in place, so an open deck stays open. */
import { Check } from "lucide-vue-next";

const { locale, locales } = useI18n();
const switchLocalePath = useSwitchLocalePath();
const { go } = usePageNav();

const choose = (event: MouseEvent, path: string) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  go(path);
};
</script>

<template>
  <AppDialog name="language" :title="$t('Change language')">
    <div class="menu-list">
      <a
        v-for="entry in locales"
        :key="entry.code"
        :href="switchLocalePath(entry.code)"
        :lang="entry.language"
        :hreflang="entry.language"
        :aria-current="entry.code === locale ? 'true' : undefined"
        @click="choose($event, switchLocalePath(entry.code))"
      >
        {{ entry.name }}
        <Check v-if="entry.code === locale" class="ml-auto" aria-hidden="true" />
      </a>
    </div>
  </AppDialog>
</template>
