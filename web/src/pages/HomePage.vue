<script setup lang="ts">
// Home: this month at a glance, shortcuts, spending by category, and the newest entries.
import { computed, onMounted, ref, watch } from 'vue'
import { failureMessage } from '@/lib/api'
import { loadEntries } from '@/lib/entries'
import { currentMonth } from '@/lib/month'
import { session } from '@/lib/session'
import type { EntryList } from '@/lib/types'
import BaseCard from '@/components/BaseCard.vue'
import CategoryDonut from '@/components/CategoryDonut.vue'
import EntryRows from '@/components/EntryRows.vue'
import MonthSummary from '@/components/MonthSummary.vue'
import QuickActions from '@/components/QuickActions.vue'

const RECENT_COUNT = 5
const month = currentMonth()
const monthLabel = new Date().toLocaleString('en-GB', { month: 'long', year: 'numeric' })
const list = ref<EntryList | null>(null)
const problem = ref('')
const recent = computed(() => list.value?.entries.slice(0, RECENT_COUNT) ?? [])

async function load(): Promise<void> {
  try {
    list.value = await loadEntries(session.businessId, month)
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

onMounted(load)
watch(() => session.businessId, load)
</script>

<template>
  <div class="grid gap-5 lg:grid-cols-2">
    <p v-if="problem" class="text-plum lg:col-span-2">{{ problem }}</p>
    <div class="space-y-5">
      <MonthSummary v-if="list" :list="list" :month-label="monthLabel" />
      <QuickActions />
    </div>
    <BaseCard title="Spending by category">
      <CategoryDonut :entries="list?.entries ?? []" />
    </BaseCard>
    <BaseCard title="Recent entries" link-to="/entries" link-label="View all" class="lg:col-span-2">
      <EntryRows :entries="recent" />
    </BaseCard>
  </div>
</template>
