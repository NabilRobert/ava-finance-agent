<script setup lang="ts">
// Every entry, filtered by month, by spending or income, and by category, with receipts
// to attach. A ledger table on a desktop; a list on a phone.
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { loadEntries } from '@/lib/entries'
import { failureMessage } from '@/lib/failure'
import { monthName } from '@/lib/dates'
import { formatMoney } from '@/lib/money'
import { currentMonth } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import type { Entry, EntryList } from '@/lib/types'
import AttachButton from '@/components/AttachButton.vue'
import EntryRows from '@/components/EntryRows.vue'
import EntryTable from '@/components/entries/EntryTable.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

type Direction = '' | Entry['direction']

const { t, locale } = useI18n()
const month = ref(currentMonth()) // '' for every month
const direction = ref<Direction>('')
const category = ref('') // '' for every category
const list = ref<EntryList | null>(null)
const isLoading = ref(true)
const problem = ref('')

const directions = computed(() => [
  { value: 'spending' as Direction, label: t('common.spending') },
  { value: 'income' as Direction, label: t('common.income') },
  { value: '' as Direction, label: t('common.all') },
])
const categories = computed(() =>
  [...new Set((list.value?.entries ?? []).map((entry) => entry.category ?? 'Lainnya'))].sort(),
)
const shown = computed(() => {
  const entries = list.value?.entries ?? []
  return category.value ? entries.filter((entry) => (entry.category ?? 'Lainnya') === category.value) : entries
})
// The server's totals cover every entry, even past the 200 shown; a category filter is ours.
const totalOf = (kind: Entry['direction']): number =>
  category.value
    ? shown.value
        .filter((entry) => entry.direction === kind && entry.currency === 'IDR')
        .reduce((sum, entry) => sum + entry.amount_minor, 0)
    : (list.value?.totals_minor_units[kind]?.IDR ?? 0)
const loadingText = computed(() =>
  t('entries.loading', { month: month.value ? monthName(locale.value as Lang, month.value) : t('entries.allMonths') }),
)

async function load(): Promise<void> {
  isLoading.value = true
  try {
    list.value = await loadEntries(session.businessId, month.value, direction.value)
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isLoading.value = false
  }
}

onMounted(load)
watch([() => session.businessId, month, direction], load)
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex flex-wrap items-center gap-3 md:gap-4" :class="isLoading ? 'opacity-55' : ''">
      <input
        v-model="month"
        type="month"
        class="field min-w-[200px] flex-1 md:flex-none"
        :aria-label="$t('entries.month')"
      />
      <SegmentedControl
        v-model="direction"
        :options="directions"
        :label="$t('entries.direction')"
        class="md:w-auto"
        stretch
      />
      <select v-model="category" class="field max-md:w-full" :aria-label="$t('common.category')">
        <option value="">{{ $t('common.allCategories') }}</option>
        <option v-for="name in categories" :key="name" :value="name">{{ name }}</option>
      </select>
      <div
        v-if="list && !isLoading"
        class="flex flex-wrap gap-x-6 gap-y-1 text-base whitespace-nowrap md:ml-auto md:gap-x-7"
        data-test="totals"
      >
        <span class="text-muted">{{ $t('common.entriesCount', { n: shown.length }) }}</span>
        <span
          >{{ $t('common.out') }} <b>{{ formatMoney(totalOf('spending'), 'IDR') }}</b></span
        >
        <span
          >{{ $t('common.in') }} <b class="text-pos">+{{ formatMoney(totalOf('income'), 'IDR') }}</b></span
        >
      </div>
    </div>
    <p v-if="isLoading" class="m-0 text-base text-muted italic">{{ loadingText }}</p>
    <p v-if="problem" class="m-0 text-neg" role="alert">{{ problem }}</p>
    <EntryTable class="max-md:hidden" :entries="shown" :business-id="session.businessId" :loading="isLoading" />
    <EntryRows v-if="!isLoading" class="md:hidden" :entries="shown">
      <template #default="{ entry }">
        <AttachButton :entry="entry" :business-id="session.businessId" />
      </template>
    </EntryRows>
    <LoadingBlock v-else class="md:hidden" kind="rows" />
    <p v-if="list?.is_truncated" class="m-0 text-sm text-muted">{{ $t('entries.truncated') }}</p>
  </div>
</template>
