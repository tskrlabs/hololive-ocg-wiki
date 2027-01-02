<script setup lang="ts">
/** Search, on a phone with a deck open, where the bar has no room for the field. */
const dialogs = useDialogs();
</script>

<template>
  <AppDialog name="find" :title="$t('Search cards')" place="top">
    <div class="p-4">
      <SearchField autofocus class="border border-border-strong" @searched="dialogs.close()" />
    </div>
  </AppDialog>
</template>
