<script setup lang="ts">
// A request in full on Proses Yosan, for finding bugs (D33, 2026-12-08): shown only for
// the admin's own requests and for people who accepted agreement v3. The message, what
// Yosan read from it (or its answer), and the draft as it waits or the entry as saved, on
// the sunk colour (boards Activity, DesktopActivity), each amount in its kind's colour.
import { computed } from 'vue'
import type { ActivityDetails, EntryShape } from '@/lib/activity'
import { changesBetween } from '@/lib/activityStories'
import { formatMoney } from '@/lib/money'

interface Part {
  text: string
  tone?: 'neg' | 'pos' // an amount: spending or income
}

const props = defineProps<{ details: ActivityDetails }>()

function amountOf(shape: EntryShape): string {
  if (shape.amount_minor != null) return formatMoney(shape.amount_minor, shape.currency)
  return (shape.amount_choices ?? []).map((choice) => formatMoney(choice, shape.currency)).join(' / ')
}

// "kopi · Rp25.000 · 8 Dec 2026 08:15 · Makan", or the readings of an unclear amount.
function partsOf(shape: EntryShape): Part[] {
  const amount = amountOf(shape)
  const isIncome = shape.direction === 'income'
  const when = [shape.occurred_on, shape.occurred_time].filter(Boolean).join(' ')
  const parts: Part[] = []
  if (shape.transaction_name) parts.push({ text: shape.transaction_name })
  if (amount) parts.push({ text: `${isIncome ? '+' : ''}${amount}`, tone: isIncome ? 'pos' : 'neg' })
  for (const text of [when, shape.category, shape.why]) if (text) parts.push({ text })
  return parts
}

const rows = computed(() => {
  const shown: { label: string; parts: Part[] }[] = []
  const { read, draft, entry } = props.details
  if (read) shown.push({ label: 'activity.details.read', parts: partsOf(read) })
  if (draft) shown.push({ label: 'activity.details.draftNow', parts: partsOf(draft) })
  const changed = changesBetween(read, entry)
  if (changed.length) shown.push({ label: 'activity.details.changed', parts: [{ text: changed.join(' · ') }] })
  if (entry) shown.push({ label: 'activity.details.entryNow', parts: partsOf(entry) })
  return shown
})
</script>

<template>
  <dl
    class="m-0 grid grid-cols-[92px_minmax(0,1fr)] gap-x-2.5 gap-y-1.5 rounded-[14px] bg-sunk p-3 md:grid-cols-[130px_minmax(0,1fr)] md:gap-x-3 md:gap-y-2 md:rounded-2xl md:px-4 md:py-3.5 md:text-sm"
    data-test="request-details"
  >
    <template v-if="details.message">
      <dt class="text-muted">{{ $t('activity.details.message') }}</dt>
      <dd class="m-0 font-semibold wraps-anywhere">{{ $t('common.quoted', { text: details.message }) }}</dd>
    </template>
    <template v-for="row in rows" :key="row.label">
      <dt class="text-muted">{{ $t(row.label) }}</dt>
      <dd class="m-0 wraps-anywhere">
        <template v-for="(part, index) in row.parts" :key="index"
          ><template v-if="index"> · </template
          ><span :class="{ 'font-bold text-neg': part.tone === 'neg', 'font-bold text-pos': part.tone === 'pos' }">{{
            part.text
          }}</span></template
        >
      </dd>
    </template>
    <template v-if="details.answer">
      <dt class="text-muted">{{ $t('activity.details.answer') }}</dt>
      <dd class="m-0 wraps-anywhere whitespace-pre-line">{{ details.answer }}</dd>
    </template>
    <template v-if="details.outcome">
      <dt class="text-muted">{{ $t('activity.details.outcome') }}</dt>
      <dd class="m-0 font-bold" :class="details.outcome === 'saved' ? 'text-(--cat-teal-ink)' : 'text-muted'">
        {{ $t(`activity.details.outcomes.${details.outcome}`) }}
      </dd>
    </template>
  </dl>
</template>
