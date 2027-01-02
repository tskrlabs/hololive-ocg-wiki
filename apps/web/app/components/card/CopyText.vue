<script setup lang="ts">
/**
 * Text that copies itself when tapped (ADR 0017 D7).
 *
 * Looks like text and answers like a button. Selecting part of it still works, and then a tap
 * copies nothing. The light box behind it is measured from the letters, so its padding is the
 * same for a name, a number or a paragraph, and no text moves.
 */
const props = withDefaults(
  defineProps<{
    /** What lands on the clipboard. */
    text: string;
    tag?: string;
  }>(),
  { tag: "span" },
);

const { copy } = useCopyText();
const element = ref<HTMLElement | null>(null);
const glow = ref<{ left: string; top: string; width: string; height: string } | null>(null);
const fading = ref(false);
let timers: ReturnType<typeof setTimeout>[] = [];

/** The box around every letter and picture, leaving out what only screen readers get. */
const measure = () => {
  const root = element.value;
  if (!root) return null;
  const boxes: DOMRect[] = [];
  const walk = (node: Node) => {
    if (node.nodeType === Node.TEXT_NODE || (node as Element).tagName === "IMG") {
      const range = document.createRange();
      range.selectNode(node);
      boxes.push(...[...range.getClientRects()].filter((b) => b.width > 1 && b.height > 1));
    } else if (!(node as Element).classList?.contains("sr-only")) {
      node.childNodes.forEach(walk);
    }
  };
  root.childNodes.forEach(walk);
  if (boxes.length === 0) return null;
  const own = root.getBoundingClientRect();
  const left = Math.min(...boxes.map((b) => b.left));
  const top = Math.min(...boxes.map((b) => b.top));
  const right = Math.max(...boxes.map((b) => b.right));
  const bottom = Math.max(...boxes.map((b) => b.bottom));
  // Letters already have about 4px of air above and below.
  const [x, y] = [8, 4];
  return {
    left: `${left - own.left - x}px`,
    top: `${top - own.top - y}px`,
    width: `${right - left + x * 2}px`,
    height: `${bottom - top + y * 2}px`,
  };
};

const onTap = async () => {
  const selection = window.getSelection();
  if (selection && !selection.isCollapsed && selection.toString().trim()) return;
  if (!(await copy(props.text))) return;
  timers.forEach(clearTimeout);
  fading.value = false;
  glow.value = measure();
  timers = [
    setTimeout(() => { fading.value = true; }, 1100),
    setTimeout(() => { glow.value = null; }, 1360),
  ];
};
onBeforeUnmount(() => timers.forEach(clearTimeout));
</script>

<template>
  <!-- `click` on the element itself: an iPhone sends none for plain text to a listener above. -->
  <component
    :is="tag"
    ref="element"
    class="copy"
    :class="{ lifted: glow }"
    role="button"
    tabindex="0"
    :title="$t('card.tapToCopy')"
    data-copy
    @click="onTap"
    @keydown.enter.prevent="onTap"
    @keydown.space.prevent="onTap"
  >
    <slot>{{ text }}</slot>
    <i v-if="glow" class="copy-glow" :class="{ fading }" :style="glow" aria-hidden="true" />
  </component>
</template>

<style scoped>
.copy {
  border-radius: 6px;
  cursor: pointer;
  user-select: text;
  -webkit-user-select: text;
  text-decoration: underline dotted transparent 1px;
  text-underline-offset: 5px;
}
.copy:hover {
  text-decoration-color: var(--border-strong);
}
.copy.lifted {
  position: relative;
  isolation: isolate;
  text-decoration-color: transparent;
}
.copy-glow {
  position: absolute;
  z-index: -1;
  border-radius: 9px;
  background: color-mix(in oklab, var(--foreground) 15%, transparent);
  pointer-events: none;
  transition: opacity 0.25s;
}
.copy-glow.fading {
  opacity: 0;
}
</style>
