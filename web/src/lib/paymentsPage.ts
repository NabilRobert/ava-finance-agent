// The Pembayaran page's state (D136): one list at a time (Menunggu, Berakhir minggu ini or
// Riwayat), found by a search Ava runs, a page of older ones at a time, and the admin's
// actions. After each action the list loads again from the top, so what moved to another list
// leaves this one. An action refused because the request had changed meanwhile says so and
// loads the list again too, so the admin decides on what is true now.
import { computed, ref, watch } from 'vue'
import { ApiError } from './api'
import { useBusyAction } from './busyAction'
import { failureMessage } from './failure'
import { i18n } from '@/i18n'
import {
  decidePayment,
  loadPayments,
  rejectPayment,
  type PaymentAction,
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
  const list = ref<PaymentList | null>(null)
  const isLoading = ref(true)
  const hasFailed = ref(false)

  // `older`: add the next page under what is shown; otherwise start again at the newest.
  async function load(older = false): Promise<void> {
    isLoading.value = true
    hasFailed.value = false
    const before = older ? (list.value?.next ?? null) : null
    try {
      const page = await loadPayments({ view: view.value, search: search.value, before })
      const shown = older && list.value ? list.value.items : []
      list.value = { ...page, items: [...shown, ...page.items] }
    } catch {
      hasFailed.value = true
    } finally {
      isLoading.value = false
    }
  }

  watch([view, search], () => load())
  return { view, search, list, isLoading, hasFailed, load }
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
    if (isDone || wasChanged) await listed.load()
  }

  return { ...listed, isBusy, problem, done, isSearching, act }
}
