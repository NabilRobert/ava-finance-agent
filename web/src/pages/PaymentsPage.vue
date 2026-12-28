<script setup lang="ts">
// Admin → Pembayaran (D136): the plan requests waiting for a decision (Menunggu) and every
// request (Semua, narrowed by status, time and chat), found by name, @username, tag or code,
// with the account people see. For the admin only (pages.ts), and shown while plans are off
// too, so the bank details can be checked before anyone can pay. The state and the actions
// are in lib/paymentsPage.ts; the filters' values are lists in lib/payments.ts.
import { computed, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Option } from '@/lib/options'
import { useIncome } from '@/lib/income'
import { PAYMENT_CHANNELS, PAYMENT_STATUSES, PAYMENT_TIMES, PAYMENT_VIEWS, type PaymentView } from '@/lib/payments'
import { usePaymentsPage } from '@/lib/paymentsPage'
import IncomeCard from '@/components/payments/IncomeCard.vue'
import PaymentCard from '@/components/payments/PaymentCard.vue'
import PaymentFilters from '@/components/payments/PaymentFilters.vue'
import type { PickerOption } from '@/components/ui/PickerMenu.vue'
import PayToCard from '@/components/plan/PayToCard.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import NoteBox from '@/components/ui/NoteBox.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import SearchBox from '@/components/ui/SearchBox.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import StatusToast from '@/components/ui/StatusToast.vue'

const { t } = useI18n()
const {
  view,
  search,
  filters,
  isFiltered,
  list,
  isLoading,
  hasFailed,
  load,
  resetFilters,
  isBusy,
  problem,
  done,
  isSearching,
  act,
} = usePaymentsPage()
// Income moves with Setujui, Batalkan and Dikembalikan, so each decision reads it again.
const income = useIncome()
watch(done, (action) => {
  if (action) void income.load()
})
const views = computed<Option<PaymentView>[]>(() =>
  PAYMENT_VIEWS.map((value) => ({ value, label: t(`payments.views.${value}`) })),
)

// A filter's menu: its "every" choice first, then each value in the words for it.
function menuOf<V extends string>(
  every: string,
  values: readonly V[],
  wordOf: (value: V) => string,
): PickerOption<V | ''>[] {
  const options: PickerOption<V | ''>[] = [{ value: '', label: every }]
  return options.concat(values.map((value) => ({ value, label: wordOf(value) })))
}
const statuses = computed(() =>
  menuOf(t('payments.filters.everyStatus'), PAYMENT_STATUSES, (value) => t(`payments.filters.statuses.${value}`)),
)
const times = computed(() =>
  menuOf(t('payments.filters.anyTime'), PAYMENT_TIMES, (value) => t(`payments.filters.times.${value}`)),
)
const channels = computed(() =>
  menuOf(t('payments.filters.everyChannel'), PAYMENT_CHANNELS, (value) => t(`payments.channels.${value}`)),
)

const emptyTitle = computed(() => {
  if (isFiltered.value) return t('payments.noMatch')
  if (isSearching.value) return t('payments.emptySearch')
  return t(`payments.empty.${view.value}`)
})

onMounted(() => {
  void load()
  void income.load()
})
</script>

<template>
  <div class="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
    <div class="flex min-w-0 flex-col gap-4">
      <!-- The search has a row of its own at every width: beside the lists, its placeholder was
           cut at desktop width. -->
      <div class="flex flex-col items-start gap-3">
        <SegmentedControl
          v-model="view"
          class="max-w-full"
          :options="views"
          :label="$t('payments.viewLabel')"
          dense
          scrolls-on-phone
        />
        <SearchBox
          v-model="search"
          class="w-full min-w-0"
          :label="$t('payments.search')"
          :placeholder="$t('payments.search')"
          :clear-label="$t('payments.searchClear')"
        />
        <!-- Menunggu takes no filters (lib/payments.ts sends none with it), so none shows. -->
        <PaymentFilters
          v-if="view === 'all'"
          v-model:status="filters.status"
          v-model:when="filters.when"
          v-model:channel="filters.channel"
          class="w-full"
          :statuses="statuses"
          :times="times"
          :channels="channels"
          :is-filtered="isFiltered"
          @reset="resetFilters"
        />
      </div>
      <StatusToast v-if="done" :text="$t(`payments.done.${done}`)" />
      <ProblemNote v-if="problem" :text="problem" />
      <LoadingBlock v-if="isLoading && !list" kind="rows" />
      <ErrorState
        v-else-if="hasFailed && !list"
        :title="$t('payments.loadFailed')"
        :note="$t('payments.loadFailedNote')"
        @retry="load()"
      />
      <EmptyState v-else-if="list && list.items.length === 0" :title="emptyTitle">
        <template v-if="isFiltered" #action>
          <button type="button" class="btn btn-plum" data-test="payments-reset-empty" @click="resetFilters">
            {{ $t('insights.reset') }}
          </button>
        </template>
      </EmptyState>
      <template v-else-if="list">
        <PaymentCard
          v-for="item in list.items"
          :key="item.request.request_id"
          :item="item"
          :busy="isBusy"
          @act="(action, reason) => act(item, action, reason)"
        />
        <button
          v-if="list.next"
          type="button"
          class="btn btn-quiet self-center"
          :disabled="isLoading"
          data-test="payments-more"
          @click="load(true)"
        >
          {{ $t('payments.more') }}
        </button>
      </template>
    </div>
    <aside class="flex flex-col gap-3">
      <IncomeCard
        :months="income.months.value"
        :is-loading="income.isLoading.value"
        :has-failed="income.hasFailed.value"
        @retry="income.load"
      />
      <PayToCard v-if="list?.pay_to" :pay-to="list.pay_to" :amount="null" />
      <NoteBox v-if="list && !list.pay_to" kind="alert" warn :text="$t('payments.payTo.missing')" />
      <p v-else-if="list" class="m-0 text-[13px] text-muted">{{ $t('payments.payTo.note') }}</p>
    </aside>
  </div>
</template>
