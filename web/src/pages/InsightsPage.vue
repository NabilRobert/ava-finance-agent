<script setup lang="ts">
// Trends: spending by month for a year, and by category for the month you pick.
import { onMounted, ref, watch } from 'vue'
import { failureMessage } from '@/lib/api'
import { loadEntries, loadMonthly, type MonthlyTotals } from '@/lib/entries'
import { currentMonth } from '@/lib/month'
import { session } from '@/lib/session'
import type { Entry } from '@/lib/types'
import BaseCard from '@/components/BaseCard.vue'
import CategoryDonut from '@/components/CategoryDonut.vue'
import SpendingChart from '@/components/SpendingChart.vue'

const CHART_MONTHS = 12
const month = ref(currentMonth())
const monthly = ref<MonthlyTotals | null>(null)
const entries = ref<Entry[]>([])
const problem = ref('')

async function load(): Promise<void> {
  try {
    monthly.value = await loadMonthly(session.businessId, CHART_MONTHS)
    entries.value = (await loadEntries(session.businessId, month.value, 'spending')).entries
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

onMounted(load)
watch([() => session.businessId, month], load)
</script>

<template>
  <div class="grid gap-5 lg:grid-cols-2">
    <p v-if="problem" class="text-plum lg:col-span-2">{{ problem }}</p>
    <BaseCard title="Spending by month" class="lg:col-span-2">
      <SpendingChart v-if="monthly" :totals="monthly.months" :since="monthly.since" :months="CHART_MONTHS" />
    </BaseCard>
    <BaseCard title="By category">
      <input v-model="month" type="month" class="field mb-4" aria-label="Month" />
      <CategoryDonut :entries="entries" />
    </BaseCard>
  </div>
</template>
