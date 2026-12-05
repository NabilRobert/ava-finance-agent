<script setup lang="ts">
// A list of entries; each row can carry an extra button (attaching a receipt).
import type { Entry } from '@/lib/types'
import EntryRow from './EntryRow.vue'

defineProps<{ entries: Entry[] }>()
</script>

<template>
  <ul class="divide-y divide-line">
    <EntryRow v-for="entry in entries" :key="entry.entry_id" :entry="entry">
      <slot :entry="entry" />
    </EntryRow>
    <li v-if="!entries.length" class="py-6 text-center text-muted">No entries yet.</li>
  </ul>
</template>
