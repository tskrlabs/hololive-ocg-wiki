<!--
  The frame around every page (ADR 0017 D5).

  The document scrolls. It used to be a fixed box with a scrolling middle (ADR 0009 D12), which
  kept a phone's address bar on screen for good and left the page no way to run under the bar.
-->
<template>
  <div class="site">
    <SpotlightLight />
    <a href="#content" class="skip">{{ $t("bar.skip") }}</a>
    <SiteHeader />
    <main id="content" tabindex="-1"><slot /></main>
    <SiteDock />
  </div>
</template>

<style scoped>
.site {
  position: relative;
  z-index: 0;
  min-height: 100dvh;
  overflow-x: clip;
}
main {
  outline: 0;
}
/* Past the header in one Tab. */
.skip {
  position: absolute;
  z-index: 60;
  top: 8px;
  left: 8px;
  padding: 10px 16px;
  border-radius: 12px;
  background: var(--foreground);
  color: var(--background);
  font-weight: 700;
  translate: 0 -80px;
}
.skip:focus {
  translate: 0 0;
}
</style>
