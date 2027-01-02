<!-- A filled triangle, so that "over the limit" is a shape and a word and never only a colour. -->
<template>
  <svg viewBox="0 0 24 24" class="warning-icon" aria-hidden="true">
    <path d="M12 2 23 21.5H1z" fill="currentColor" />
    <path
      d="M12 9v6M12 18v.4"
      stroke="var(--mark, #fff)"
      stroke-width="2.6"
      stroke-linecap="round"
    />
  </svg>
</template>

<style scoped>
.warning-icon {
  display: inline-block;
  width: 1.15em;
  height: 1.15em;
  margin-right: 0.3em;
  vertical-align: -0.17em;
}
</style>
