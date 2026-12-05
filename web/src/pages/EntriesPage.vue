<script setup lang="ts">
// Every entry, filtered by month and by spending or income, with receipts to attach.
import { onMounted, ref, watch } from 'vue'
import { failureMessage } from '@/lib/api'
import { loadEntries } from '@/lib/entries'
import { formatMoney } from '@/lib/money'
import { currentMonth } from '@/lib/month'
import { session } from '@/lib/session'
import type { EntryList } from '@/lib/types'
import AttachButton from '@/components/AttachButton.vue'
import BaseCard from '@/components/BaseCard.vue'
import EntryRows from '@/components/EntryRows.vue'

const month = ref(currentMonth()) // '' for every month
const direction = ref('')
const list = ref<EntryList | null>(null)
const problem = ref('')

async function load(): Promise<void> {
  try {
    list.value = await loadEntries(session.businessId, month.value, direction.value)
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

onMounted(load)
watch([() => session.businessId, month, direction], load)
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap gap-2">
      <input v-model="month" type="month" class="field" aria-label="Month" />
      <select v-model="direction" class="field" aria-label="Direction">
        <option value="">Spending and income</option>
        <option value="spending">Spending</option>
        <option value="income">Income</option>
      </select>
    </div>
    <p v-if="problem" class="text-plum">{{ problem }}</p>
    <BaseCard v-if="list">
      <p class="mb-1 text-sm text-muted" data-test="totals">
        Spent {{ formatMoney(list.totals_minor_units.spending?.IDR ?? 0, 'IDR') }} · Income
        {{ formatMoney(list.totals_minor_units.income?.IDR ?? 0, 'IDR') }}
      </p>
      <EntryRows :entries="list.entries">
        <template #default="{ entry }">
          <AttachButton :entry="entry" :business-id="session.businessId" />
        </template>
      </EntryRows>
      <p v-if="list.is_truncated" class="mt-2 text-sm text-muted">
        Showing the newest 200; pick a month to see the rest.
      </p>
    </BaseCard>
  </div>
</template>
