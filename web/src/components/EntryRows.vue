<script setup lang="ts">
// A short list of entries; each row can carry an extra button (attaching a receipt).
import type { Entry } from '@/lib/types'
import EntryRow from './EntryRow.vue'

defineProps<{ entries: Entry[] }>()
</script>

<template>
  <ul class="m-0 list-none p-0">
    <EntryRow v-for="entry in entries" :key="entry.entry_id" :entry="entry">
      <slot :entry="entry" />
    </EntryRow>
    <li v-if="!entries.length" class="py-6 text-muted">{{ $t('entries.empty') }}</li>
  </ul>
</template>
