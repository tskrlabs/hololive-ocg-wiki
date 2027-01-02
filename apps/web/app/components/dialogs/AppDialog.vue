<script setup lang="ts">
/**
 * One dialog: a title, an X, and a body that scrolls (ADR 0017 D5).
 *
 * X, Esc and a press outside all go through `useDialogs().close`, which is one step back in the
 * history. `reka-ui` keeps the focus inside and gives it back.
 */
import { X } from "lucide-vue-next";
import {
  DialogContent,
  DialogOverlay,
  DialogPortal,
  DialogRoot,
  DialogTitle,
} from "reka-ui";

import type { DialogName } from "~/composables/useDialogs";

const props = withDefaults(
  defineProps<{
    name: DialogName;
    title: string;
    /** Where it sits. `bottom` for what was opened from the bar, in reach of the same thumb. */
    place?: "middle" | "bottom" | "top";
    wide?: boolean;
  }>(),
  { place: "middle" },
);

const dialogs = useDialogs();
const open = computed(() => dialogs.current.value?.name === props.name);
const onOpen = (value: boolean) => {
  if (!value) dialogs.close();
};
</script>

<template>
  <DialogRoot :open="open" @update:open="onOpen">
    <DialogPortal>
      <DialogOverlay class="dialog-back" />
      <DialogContent
        class="dialog"
        :class="[place, { wide }]"
        :aria-describedby="undefined"
        :data-dialog="name"
      >
        <header>
          <DialogTitle class="dialog-title"><slot name="title">{{ title }}</slot></DialogTitle>
          <button type="button" class="icon-btn" :aria-label="$t('Close')" @click="dialogs.close()">
            <X aria-hidden="true" />
          </button>
        </header>
        <div class="dialog-body"><slot /></div>
        <footer v-if="$slots.footer"><slot name="footer" /></footer>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<style scoped>
.dialog-back {
  position: fixed;
  z-index: 50;
  inset: 0;
  background: rgb(0 0 0 / 0.5);
}
.dialog {
  position: fixed;
  z-index: 51;
  inset: 0;
  display: flex;
  flex-direction: column;
  width: min(520px, calc(100vw - 20px));
  height: fit-content;
  max-height: min(760px, calc(100dvh - 90px));
  margin: auto;
  overflow: hidden;
  border: 1px solid var(--border-strong);
  border-radius: 20px;
  background: var(--card);
  color: var(--foreground);
  box-shadow: 0 20px 60px rgb(0 0 0 / 0.35);
  outline: 0;
}
.dialog.wide {
  width: min(1120px, calc(100vw - 24px));
}
.dialog.bottom {
  margin-bottom: max(12px, env(safe-area-inset-bottom));
}
.dialog.top {
  margin-top: max(12px, env(safe-area-inset-top));
}
header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 8px 8px 20px;
  border-bottom: 1px solid var(--border);
}
.dialog-title {
  font-size: 18px;
  font-weight: 800;
  line-height: 1.3;
  overflow-wrap: anywhere;
}
.dialog-body {
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
}
footer {
  display: flex;
  gap: 8px;
  padding: 10px 16px;
  border-top: 1px solid var(--border);
}

.dialog[data-state="open"] { animation: dialog-rise 0.24s cubic-bezier(0.2, 0.8, 0.2, 1); }
.dialog[data-state="closed"] { animation: dialog-sink 0.18s ease-in forwards; }
.dialog-back[data-state="open"] { animation: dialog-fade 0.24s; }
.dialog-back[data-state="closed"] { animation: dialog-fade 0.18s reverse forwards; }
@keyframes dialog-rise { from { transform: translateY(36px); opacity: 0; } }
@keyframes dialog-sink { to { transform: translateY(36px); opacity: 0; } }
@keyframes dialog-fade { from { opacity: 0; } }
</style>
