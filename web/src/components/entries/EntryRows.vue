<script setup lang="ts">
// A short list of entries (component sheet: EntryRow); each row can carry an extra button
// (attaching a receipt). byDay groups them under the day's heading ("Senin, 7 Desember"),
// and each row then shows only its time.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayHeading, withDayHeadings } from '@/lib/dates'
import type { Lang } from '@/lib/preferences'
import type { Entry } from '@/lib/types'
import EntryRow from './EntryRow.vue'

const props = defineProps<{ entries: Entry[]; byDay?: boolean }>()
const { locale } = useI18n()
// The entries in their order, with a heading before the first of each day when grouped.
const rows = computed(() =>
  props.byDay
    ? withDayHeadings(
        props.entries,
        (entry) => entry.occurred_on,
        (day) => dayHeading(locale.value as Lang, day),
      )
    : props.entries.map((item) => ({ item, heading: '' })),
)
</script>

<template>
  <ul class="m-0 list-none p-0">
    <template v-for="row in rows" :key="row.item.entry_id">
      <li v-if="row.heading" class="mt-2 mb-0.5 text-xs font-semibold text-muted first:mt-1.5">{{ row.heading }}</li>
      <EntryRow :entry="row.item" :time-only="byDay">
        <slot :entry="row.item" />
      </EntryRow>
    </template>
    <li v-if="!entries.length" class="py-6 text-muted">{{ $t('entries.empty') }}</li>
  </ul>
</template>
