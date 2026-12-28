<script setup lang="ts">
// Admin → Pembayaran (D136): the plan requests waiting for a decision, the plans ending this
// week and the history, found by name, @username, tag or code, with the account people see.
// For the admin only (pages.ts), and shown while plans are off too, so the bank details can
// be checked before anyone can pay. The state and the actions are in lib/paymentsPage.ts.
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Option } from '@/lib/options'
import { PAYMENT_VIEWS, type PaymentView } from '@/lib/payments'
import { usePaymentsPage } from '@/lib/paymentsPage'
import PaymentCard from '@/components/payments/PaymentCard.vue'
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
const { view, search, list, isLoading, hasFailed, load, isBusy, problem, done, isSearching, act } = usePaymentsPage()
const views = computed<Option<PaymentView>[]>(() =>
  PAYMENT_VIEWS.map((value) => ({ value, label: t(`payments.views.${value}`) })),
)
const emptyTitle = computed(() => (isSearching.value ? t('payments.emptySearch') : t(`payments.empty.${view.value}`)))

onMounted(() => load())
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
      <EmptyState v-else-if="list && list.items.length === 0" :title="emptyTitle" />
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
      <PayToCard v-if="list?.pay_to" :pay-to="list.pay_to" :amount="null" />
      <NoteBox v-if="list && !list.pay_to" kind="alert" warn :text="$t('payments.payTo.missing')" />
      <p v-else-if="list" class="m-0 text-[13px] text-muted">{{ $t('payments.payTo.note') }}</p>
    </aside>
  </div>
</template>
