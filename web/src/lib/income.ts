// The admin's income from the plans on Pembayaran (D143): each month's approved payments and
// their sum, from Ava through /api/admin/payments/income, and the CSV to download. Ava counts
// by the day of the approval on the admin's calendar (WIB), leaving out undone and returned
// payments, and gives what was sent back on its own; this file only splits this month from the
// earlier ones.
import { computed, ref } from 'vue'
import { getJson } from './api'
import { currentMonth } from './month'

export interface MonthIncome {
  first_day: string // the month's first day, "2027-03-01"
  currency: string
  payments: number // approved that month and kept: not undone, not sent back
  amount_minor: number
  returned_payments: number // approved that month and sent back, in neither number above
  returned_minor: number
}

export interface Income {
  months: MonthIncome[] // newest first; a month with no approval is left out
}

export const INCOME_FILE_URL = '/api/admin/payments/income.csv'

export const loadIncome = (): Promise<Income> => getJson<Income>('/api/admin/payments/income')

// The device's month stands in for the admin's: the admin is in WIB, as Ava's months are.
export function splitIncome(months: MonthIncome[], today: Date = new Date()) {
  const thisMonth = currentMonth(today)
  const current = months.find((month) => month.first_day.startsWith(thisMonth)) ?? null
  const earlier = months.filter((month) => month !== current)
  return { thisMonth, current, earlier }
}

export function useIncome() {
  const months = ref<MonthIncome[]>([])
  const isLoading = ref(true)
  const hasFailed = ref(false)

  async function load(): Promise<void> {
    isLoading.value = true
    hasFailed.value = false
    try {
      months.value = (await loadIncome()).months
    } catch {
      hasFailed.value = true
    } finally {
      isLoading.value = false
    }
  }

  const split = computed(() => splitIncome(months.value))
  return { months, split, isLoading, hasFailed, load }
}
