<script setup lang="ts">
/**
 * A notice's rules: the translation, and the Japanese it came from.
 *
 * Always both, because only one of them is the rule. Rendered as text, never as HTML: it
 * is copied from another site.
 */
import { noticeText, type AnyNotice } from "~/composables/notices";

const props = defineProps<{ notice: AnyNotice }>();
const { locale } = useI18n();
const text = computed(() => noticeText(props.notice, locale.value));
</script>

<template>
  <div class="grid gap-4 text-sm leading-6" :class="text.body && !text.isSource ? 'md:grid-cols-2' : ''">
    <div v-if="!text.isSource && text.body" class="min-w-0">
      <p class="mb-1 text-xs font-medium text-muted-foreground">
        {{ $t("eventRules.translation") }}
      </p>
      <p class="break-words whitespace-pre-line">{{ text.body }}</p>
    </div>

    <div class="min-w-0">
      <p v-if="!text.isSource" class="mb-1 text-xs font-medium text-muted-foreground">
        {{ text.body ? $t("eventRules.original") : $t("eventRules.untranslated") }}
      </p>
      <p lang="ja" class="break-words whitespace-pre-line">{{ text.original.body }}</p>
    </div>
  </div>
</template>
