<script setup lang="ts">
// The person's (or business's) entries: add one, filter, see totals and the chart,
// and attach a receipt to an entry.
import { onMounted, ref, watch } from 'vue'
import { ApiError, getJson } from '@/lib/api'
import { formatMoney } from '@/lib/money'
import type { EntryList, MonthTotal } from '@/lib/types'
import AddEntry from './AddEntry.vue'
import AttachButton from './AttachButton.vue'
import SpendingChart from './SpendingChart.vue'

const CHART_MONTHS = 12

const props = defineProps<{ businessId: string | null }>()
const month = ref('') // YYYY-MM, or '' for all
const direction = ref('')
const list = ref<EntryList | null>(null)
const monthly = ref<{ since: string; months: MonthTotal[] } | null>(null)
const problem = ref('')

function lastDayOf(yearMonth: string): string {
  const [year = 0, monthNumber = 1] = yearMonth.split('-').map(Number)
  return new Date(Date.UTC(year, monthNumber, 0)).toISOString().slice(0, 10)
}

async function load(): Promise<void> {
  const filters = {
    business_id: props.businessId,
    direction: direction.value,
    date_from: month.value ? `${month.value}-01` : null,
    date_to: month.value ? lastDayOf(month.value) : null,
  }
  try {
    list.value = await getJson<EntryList>('/api/entries', filters)
    monthly.value = await getJson('/api/entries/monthly', { business_id: props.businessId, months: CHART_MONTHS })
    problem.value = ''
  } catch (error) {
    problem.value = error instanceof ApiError ? `Ava refused: ${error.reason}` : "Couldn't reach Ava."
  }
}

onMounted(load)
watch([() => props.businessId, month, direction], load)
</script>

<template>
  <div class="space-y-4">
    <AddEntry :business-id="businessId" @saved="load" />
    <SpendingChart v-if="monthly" :totals="monthly.months" :since="monthly.since" :months="CHART_MONTHS" />
    <div class="flex flex-wrap gap-2">
      <input v-model="month" type="month" class="rounded border px-2 py-1" aria-label="Month" />
      <select v-model="direction" class="rounded border px-2 py-1" aria-label="Direction">
        <option value="">Spending and income</option>
        <option value="spending">Spending</option>
        <option value="income">Income</option>
      </select>
    </div>
    <p v-if="problem" class="text-red-700">{{ problem }}</p>
    <template v-if="list">
      <p class="text-sm text-stone-600" data-test="totals">
        Spent {{ formatMoney(list.totals_minor_units.spending?.IDR ?? 0, 'IDR') }} · Income
        {{ formatMoney(list.totals_minor_units.income?.IDR ?? 0, 'IDR') }}
      </p>
      <ul class="divide-y divide-stone-200 rounded border border-stone-200 bg-white">
        <li v-for="entry in list.entries" :key="entry.entry_id" class="flex items-center justify-between gap-2 p-2">
          <span>
            <span class="text-stone-500">{{ entry.occurred_on }}</span> {{ entry.transaction_name }}
            <span v-if="entry.category" class="text-xs text-stone-500">({{ entry.category }})</span>
          </span>
          <span class="flex items-center gap-2">
            <span :class="entry.direction === 'income' ? 'text-emerald-700' : ''">
              {{ formatMoney(entry.amount_minor, entry.currency) }}
            </span>
            <AttachButton :entry="entry" :business-id="businessId" />
          </span>
        </li>
        <li v-if="!list.entries.length" class="p-2 text-stone-500">No entries yet.</li>
      </ul>
      <p v-if="list.is_truncated" class="text-sm text-stone-500">
        Showing the newest 200; filter by month to see more.
      </p>
    </template>
  </div>
</template>
