<script setup lang="ts">
/** Every page but the card list closes, and Esc does the same (ADR 0017 D5). */
import { X } from "lucide-vue-next";

const { closePage } = usePageNav();
const { current: dialog } = useDialogs();

useEventListener(window, "keydown", (event: KeyboardEvent) => {
  // Esc in a field clears or leaves the field. A dialog takes its own.
  if (event.key !== "Escape" || event.defaultPrevented || dialog.value) return;
  if ((event.target as Element | null)?.closest?.("input, textarea, select, [role='listbox']")) return;
  event.preventDefault();
  closePage();
});
</script>

<template>
  <button type="button" class="icon-btn round page-close" :aria-label="$t('Close')" @click="closePage">
    <X aria-hidden="true" />
  </button>
</template>

<style scoped>
.page-close {
  position: sticky;
  z-index: 5;
  top: 10px;
  float: right;
  margin-bottom: -44px;
}
</style>
