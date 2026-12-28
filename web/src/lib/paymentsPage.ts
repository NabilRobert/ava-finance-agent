// The Pembayaran page's state (D136): one list at a time (Menunggu or Semua, which has
// filters), found by a search Ava runs, a page of older ones at a time, and the admin's
// actions. A new list, search or filter starts again at the newest, and only the latest load
// may fill the page, so a slow answer to an old question never replaces a newer one. After
// each action the list loads again from the top, so what moved to another list leaves this
// one. An action refused because the request had changed meanwhile says so and loads the
// list again too, so the admin decides on what is true now.
import { computed, ref, watch } from 'vue'
import { ApiError } from './api'
import { useBusyAction } from './busyAction'
import { failureMessage } from './failure'
import { i18n } from '@/i18n'
import {
  decidePayment,
  isFiltering,
  loadPayments,
  loadWaitingProofs,
  NO_FILTERS,
  rejectPayment,
  type PaymentAction,
  type PaymentFilters,
  type PaymentItem,
  type PaymentList,
  type PaymentView,
} from './payments'

const isChanged = (error: unknown): boolean => error instanceof ApiError && error.reason === 'wrong_state'

function paymentFailure(error: unknown): string {
  return isChanged(error) ? i18n.global.t('payments.changed') : failureMessage(error)
}

function decision(item: PaymentItem, action: PaymentAction, reason: string): Promise<unknown> {
  const requestId = item.request.request_id
  return action === 'reject' ? rejectPayment(requestId, reason) : decidePayment(requestId, action)
}

function usePaymentList() {
  const view = ref<PaymentView>('waiting')
  const search = ref('')
  // Kept while Menunggu is shown, which ignores them, so Semua comes back as it was left.
  const filters = ref<PaymentFilters>({ ...NO_FILTERS })
  const list = ref<PaymentList | null>(null)
  const isLoading = ref(true)
  const hasFailed = ref(false)
  const isFiltered = computed(() => view.value === 'all' && isFiltering(filters.value))
  let latestLoad = 0 // counts loads, so an answer can tell whether a newer one was asked for

  // `older`: add the next page under what is shown; otherwise start again at the newest.
  function show(page: PaymentList, older: boolean): void {
    const shown = older && list.value ? list.value.items : []
    list.value = { ...page, items: [...shown, ...page.items] }
  }

  async function load(older = false): Promise<void> {
    const thisLoad = ++latestLoad
    isLoading.value = true
    hasFailed.value = false
    const before = older ? (list.value?.next ?? null) : null
    try {
      const page = await loadPayments({ view: view.value, search: search.value, filters: filters.value, before })
      if (thisLoad === latestLoad) show(page, older)
    } catch {
      if (thisLoad === latestLoad) hasFailed.value = true
    } finally {
      if (thisLoad === latestLoad) isLoading.value = false
    }
  }

  const resetFilters = (): void => {
    filters.value = { ...NO_FILTERS }
  }

  watch([view, search, filters], () => load(), { deep: true })
  return { view, search, filters, isFiltered, list, isLoading, hasFailed, load, resetFilters }
}

export function usePaymentsPage() {
  const listed = usePaymentList()
  const { isBusy, problem, run } = useBusyAction(paymentFailure)
  const done = ref<PaymentAction | null>(null)
  const isSearching = computed(() => listed.search.value.trim() !== '')

  async function act(item: PaymentItem, action: PaymentAction, reason: string): Promise<void> {
    done.value = null
    let wasChanged = false
    const isDone = await run(async () => {
      try {
        await decision(item, action, reason)
      } catch (error) {
        wasChanged = isChanged(error)
        throw error
      }
    })
    if (isDone) done.value = action
    if (isDone || wasChanged) {
      await listed.load()
      void loadWaitingProofs().catch(() => undefined) // the menu's count is a nicety
    }
  }

  return { ...listed, isBusy, problem, done, isSearching, act }
}
