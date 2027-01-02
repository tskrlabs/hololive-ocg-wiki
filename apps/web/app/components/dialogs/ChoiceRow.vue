<script setup lang="ts" generic="T extends string | boolean">
/** A label and two or three buttons, one of them pressed. */
defineProps<{ label: string; hint?: string; options: { value: T; label: string }[] }>();
const model = defineModel<T>({ required: true });
const id = useId();
</script>

<template>
  <div class="field-label" role="group" :aria-labelledby="id">
    <span :id="id">{{ label }}</span>
    <span v-if="hint" class="font-normal text-muted-foreground">{{ hint }}</span>
    <div class="segments">
      <button
        v-for="option in options"
        :key="String(option.value)"
        type="button"
        :aria-pressed="option.value === model"
        @click="model = option.value"
      >
        {{ option.label }}
      </button>
    </div>
  </div>
</template>
