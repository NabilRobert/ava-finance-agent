<script setup lang="ts">
// The picked month's categories: amount, share of the month, and the change from the
// month before. Clicking a row hides that category from the circle.
import { computed } from 'vue'
import { slicesOf } from '@/lib/categories'
import { formatMoney } from '@/lib/money'

const props = defineProps<{ totals: Map<string, number>; previous: Map<string, number>; monthName: string }>()
const hidden = defineModel<Set<string>>('hidden', { required: true })
const rows = computed(() => slicesOf(props.totals))
const shownTotal = computed(() =>
  rows.value.filter((row) => !hidden.value.has(row.label)).reduce((sum, row) => sum + row.total, 0),
)

function change(label: string, total: number): { text: string; tone: string } {
  const before = props.previous.get(label) ?? 0
  if (!before) return { text: '—', tone: 'text-muted' }
  const percent = Math.round(((total - before) / before) * 100)
  return { text: `${percent > 0 ? '+' : ''}${percent}%`, tone: percent > 0 ? 'text-neg' : 'text-pos' }
}

function toggle(label: string): void {
  const next = new Set(hidden.value)
  if (next.has(label)) next.delete(label)
  else next.add(label)
  hidden.value = next
}
</script>

<template>
  <div class="flex min-w-0 flex-col">
    <div
      class="grid grid-cols-[minmax(0,1fr)_110px_52px_80px] gap-3 pb-1.5 text-xs tracking-[0.07em] text-muted uppercase"
    >
      <span class="truncate">{{ $t('common.category') }} · {{ monthName }}</span>
      <span class="text-right">{{ $t('common.amount') }}</span>
      <span class="text-right">{{ $t('insights.share') }}</span>
      <span class="text-right">{{ $t('insights.vsLast') }}</span>
    </div>
    <button
      v-for="row in rows"
      :key="row.label"
      class="-mx-1.5 grid h-9 grid-cols-[minmax(0,1fr)_110px_52px_80px] items-center gap-3 border-t border-line px-1.5 text-left text-[15px] hover:bg-sunk"
      :class="hidden.has(row.label) ? 'opacity-40' : ''"
      :aria-pressed="!hidden.has(row.label)"
      @click="toggle(row.label)"
    >
      <span class="flex min-w-0 items-center gap-2" :class="hidden.has(row.label) ? 'line-through' : ''">
        <span class="size-2.5 shrink-0 rounded-xs" :style="{ background: row.color }" /><span class="truncate">{{
          row.label
        }}</span>
      </span>
      <span class="text-right">{{ formatMoney(row.total, 'IDR') }}</span>
      <span class="text-right text-muted">{{
        hidden.has(row.label) ? '—' : `${Math.round((row.total / Math.max(shownTotal, 1)) * 100)}%`
      }}</span>
      <span class="text-right" :class="change(row.label, row.total).tone">{{ change(row.label, row.total).text }}</span>
    </button>
    <p v-if="!rows.length" class="m-0 border-t border-line py-4 text-muted">{{ $t('insights.noData') }}</p>
  </div>
</template>
