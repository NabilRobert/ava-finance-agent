<script setup lang="ts">
// A request in full on Proses Yosan, for finding bugs (D33, 2026-12-08): shown only for
// the admin's own requests and for people who accepted agreement v3. The message, what
// Yosan read from it (or its answer), and the draft as it waits or the entry as saved.
import { computed } from 'vue'
import type { ActivityDetails, EntryShape } from '@/lib/activity'
import { changesBetween } from '@/lib/activityStories'
import { formatMoney } from '@/lib/money'

const props = defineProps<{ details: ActivityDetails }>()

// "kopi · Rp25.000 · 8 Dec 2026 08:15 · Makan", or the readings of an unclear amount.
function line(shape: EntryShape): string {
  const amount =
    shape.amount_minor != null
      ? formatMoney(shape.amount_minor, shape.currency)
      : (shape.amount_choices ?? []).map((choice) => formatMoney(choice, shape.currency)).join(' / ')
  const when = [shape.occurred_on, shape.occurred_time].filter(Boolean).join(' ')
  const sign = shape.direction === 'income' ? '+' : ''
  return [shape.transaction_name, amount && `${sign}${amount}`, when, shape.category, shape.why]
    .filter(Boolean)
    .join(' · ')
}

const rows = computed(() => {
  const shown: { label: string; text: string }[] = []
  if (props.details.read) shown.push({ label: 'activity.details.read', text: line(props.details.read) })
  if (props.details.draft) shown.push({ label: 'activity.details.draftNow', text: line(props.details.draft) })
  const changed = changesBetween(props.details.read, props.details.entry)
  if (changed.length) shown.push({ label: 'activity.details.changed', text: changed.join(' · ') })
  if (props.details.entry) shown.push({ label: 'activity.details.entryNow', text: line(props.details.entry) })
  return shown
})
</script>

<template>
  <dl
    class="m-0 grid grid-cols-[110px_minmax(0,1fr)] gap-x-3 gap-y-1.5 rounded-xs bg-sunk p-3 text-sm"
    data-test="request-details"
  >
    <template v-if="details.message">
      <dt class="text-muted">{{ $t('activity.details.message') }}</dt>
      <dd class="m-0 break-words">“{{ details.message }}”</dd>
    </template>
    <template v-for="row in rows" :key="row.label">
      <dt class="text-muted">{{ $t(row.label) }}</dt>
      <dd class="m-0 break-words">{{ row.text }}</dd>
    </template>
    <template v-if="details.answer">
      <dt class="text-muted">{{ $t('activity.details.answer') }}</dt>
      <dd class="m-0 break-words whitespace-pre-line">{{ details.answer }}</dd>
    </template>
    <template v-if="details.outcome">
      <dt class="text-muted">{{ $t('activity.details.outcome') }}</dt>
      <dd class="m-0">{{ $t(`activity.details.outcomes.${details.outcome}`) }}</dd>
    </template>
  </dl>
</template>
