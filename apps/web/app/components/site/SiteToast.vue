<script setup lang="ts">
/** The message at the bottom (`useNotice`), and the one place the site speaks it aloud. */
const { notice, hide } = useNotice();
const shown = ref(notice.value);
// The text stays while it fades out.
watch(notice, (now) => { if (now) shown.value = now; });

const act = () => {
  const run = notice.value?.action?.run;
  hide();
  run?.();
};
</script>

<template>
  <!-- Above an open dialog, and out of its focus trap: nothing here needs the focus. -->
  <Teleport to="body">
    <div class="toast" :class="{ on: notice, 'on-bar': shown?.onBar }" data-toast>
      <span>{{ shown?.text }}</span>
      <button v-if="shown?.action" type="button" :tabindex="notice ? 0 : -1" @click="act">
        {{ shown.action.label }}
      </button>
    </div>
    <p class="sr-only" role="status" aria-live="polite">{{ notice?.text }}</p>
  </Teleport>
</template>

<style scoped>
.toast {
  position: fixed;
  z-index: 80;
  left: 50%;
  bottom: calc(max(10px, env(safe-area-inset-bottom)) + 74px);
  display: flex;
  align-items: center;
  gap: 6px;
  width: max-content;
  max-width: calc(100vw - 24px);
  min-height: 48px;
  padding: 4px 6px 4px 16px;
  border-radius: 14px;
  background: var(--foreground);
  color: var(--background);
  font-size: 14px;
  font-weight: 600;
  line-height: 1.3;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  translate: -50% 14px;
  transition: opacity 0.2s, translate 0.2s, visibility 0.2s;
}
.toast.on {
  opacity: 1;
  visibility: visible;
  pointer-events: auto;
  translate: -50% 0;
}
.toast > span {
  padding: 6px 10px 6px 0;
}
.toast > button {
  min-height: 44px;
  padding: 0 14px;
  border-radius: 10px;
  font-weight: 800;
  text-decoration: underline;
  text-underline-offset: 4px;
  white-space: nowrap;
}
.toast :focus-visible {
  outline-color: var(--background);
}
/* "Copied": on the bar, where it covers no text, and it lets taps through. */
.toast.on-bar {
  bottom: calc(max(10px, env(safe-area-inset-bottom)) + 7px);
  justify-content: center;
  max-width: calc(100vw - 32px);
  padding: 4px 20px;
  border-radius: 15px;
  pointer-events: none;
}
.toast.on-bar > span {
  overflow: hidden;
  padding: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
