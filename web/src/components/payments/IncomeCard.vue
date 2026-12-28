<script setup lang="ts">
// Pemasukan on Pembayaran, for the admin (D143): this month's sum and how many payments made
// it, what was sent back on its own line, the earlier months under it, and the CSV with one
// line per payment. The months come
// from Ava already summed (lib/income.ts); this card only lays them out. A failed load says so
// here with a retry and leaves the rest of the page.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { monthLabel } from '@/lib/dates'
import { INCOME_FILE_URL, splitIncome, type MonthIncome } from '@/lib/income'
import { DEFAULT_CURRENCY, formatMoney } from '@/lib/money'
import type { Lang } from '@/lib/preferences'
import NoteBox from '../ui/NoteBox.vue'

const props = defineProps<{ months: MonthIncome[]; isLoading: boolean; hasFailed: boolean }>()
defineEmits<{ retry: [] }>()
const { t, locale } = useI18n()
const split = computed(() => splitIncome(props.months))
const lang = computed(() => locale.value as Lang)
const countOf = (payments: number): string => t('payments.income.count', { count: payments }, payments)
// "Dikembalikan Rp40.000 (1)", or nothing when none of that month's was sent back.
function returnedOf(month: MonthIncome | null): string {
  if (!month || month.returned_payments === 0) return ''
  const amount = formatMoney(month.returned_minor, month.currency)
  return t('payments.income.returned', { amount, count: month.returned_payments })
}

const thisMonth = computed(() => {
  const current = split.value.current
  return {
    label: monthLabel(lang.value, split.value.thisMonth),
    amount: formatMoney(current?.amount_minor ?? 0, current?.currency ?? DEFAULT_CURRENCY),
    count: countOf(current?.payments ?? 0),
    returned: returnedOf(current),
  }
})
const earlier = computed(() =>
  split.value.earlier.map((month) => ({
    key: month.first_day,
    label: monthLabel(lang.value, month.first_day.slice(0, 7)),
    amount: formatMoney(month.amount_minor, month.currency),
    count: countOf(month.payments),
    returned: returnedOf(month),
  })),
)
</script>

<template>
  <section class="card flex flex-col gap-3 p-4" data-test="income">
    <h2 class="m-0 text-lg">{{ $t('payments.income.title') }}</h2>
    <template v-if="hasFailed">
      <NoteBox kind="alert" warn :text="$t('payments.income.loadFailed')" />
      <button type="button" class="btn btn-quiet btn-sm w-fit" data-test="income-retry" @click="$emit('retry')">
        {{ $t('common.retry') }}
      </button>
    </template>
    <template v-else-if="!isLoading">
      <div class="flex flex-col gap-0.5" data-test="income-this-month">
        <span class="text-sm text-muted">{{ thisMonth.label }}</span>
        <span class="plain-figure text-[26px]" data-test="income-this-month-amount">{{ thisMonth.amount }}</span>
        <span class="text-[13px] text-muted">{{ thisMonth.count }}</span>
        <span v-if="thisMonth.returned" class="text-[13px] text-muted" data-test="income-returned">{{
          thisMonth.returned
        }}</span>
      </div>
      <ul v-if="earlier.length" class="m-0 flex list-none flex-col gap-2 border-t border-line p-0 pt-3">
        <li v-for="month in earlier" :key="month.key" class="flex flex-col gap-0.5 text-sm" data-test="income-month">
          <span class="flex items-baseline justify-between gap-3">
            <span
              >{{ month.label }} <span class="text-muted">· {{ month.count }}</span></span
            >
            <span class="plain-figure">{{ month.amount }}</span>
          </span>
          <span v-if="month.returned" class="text-[13px] text-muted" data-test="income-returned">{{
            month.returned
          }}</span>
        </li>
      </ul>
      <a :href="INCOME_FILE_URL" download class="btn btn-quiet btn-sm w-fit no-underline" data-test="income-download">
        {{ $t('payments.income.download') }}
      </a>
    </template>
  </section>
</template>
