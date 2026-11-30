<template>
  <button class="header-button" type="button">
    <font-awesome-icon icon="fa-solid fa-folder-open" />
    <span>{{ open ? "Collapse all" : "Expand all" }}</span>
  </button>
</template>

<script setup>
// Header button for the Tabulator wrappers' toggleAllGroups(). Bind `open` to
// the wrapper's `groups-open-change` event; `@click` falls through to <button>.
defineProps({
  open: { type: Boolean, default: false }
});
</script>
