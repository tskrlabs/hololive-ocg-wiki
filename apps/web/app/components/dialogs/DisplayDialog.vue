<script setup lang="ts">
/** How the site looks and moves. Every choice stays in this browser. */
const colorMode = useColorMode();
const { motion, depthArt, showOriginal, density } = usePreferences();
const { locale } = useI18n();
</script>

<template>
  <AppDialog name="display" :title="$t('display.title')">
    <div class="grid gap-4 px-5 py-4">
      <ChoiceRow
        v-model="colorMode.preference"
        :label="$t('display.theme')"
        :options="[
          { value: 'system', label: $t('display.system') },
          { value: 'light', label: $t('display.light') },
          { value: 'dark', label: $t('display.dark') },
        ]"
      />
      <ChoiceRow
        v-if="locale !== 'ja'"
        v-model="showOriginal"
        :label="$t('Show original names')"
        :options="[
          { value: true, label: $t('display.on') },
          { value: false, label: $t('display.off') },
        ]"
      />
      <ChoiceRow
        v-model="density"
        :label="$t('density.label')"
        :options="[
          { value: 'comfortable', label: $t('density.comfortable') },
          { value: 'compact', label: $t('density.compact') },
        ]"
      />
      <ChoiceRow
        v-model="depthArt"
        :label="$t('display.depth')"
        :hint="$t('display.depthHint')"
        :options="[
          { value: true, label: $t('display.on') },
          { value: false, label: $t('display.off') },
        ]"
      />
      <ChoiceRow
        v-model="motion"
        :label="$t('display.motion')"
        :hint="$t('display.motionHint')"
        :options="[
          { value: 'auto', label: $t('display.system') },
          { value: 'full', label: $t('display.full') },
          { value: 'calm', label: $t('display.calm') },
        ]"
      />
    </div>
  </AppDialog>
</template>
