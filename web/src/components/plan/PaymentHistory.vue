<script setup lang="ts">
// Riwayat pembayaran at the foot of Paket (D135): the person's own payments, newest first, a
// page at a time. With none, nothing shows. A failed load says so here with a retry and leaves
// the rest of the page as it is; what was already shown stays.
import type { OwnPayment } from '@/lib/ownPayments'
import BusyLabel from '../ui/BusyLabel.vue'
import NoteBox from '../ui/NoteBox.vue'
import OwnPaymentLine from './OwnPaymentLine.vue'

defineProps<{ items: OwnPayment[]; hasMore: boolean; isLoading: boolean; hasFailed: boolean }>()
defineEmits<{ more: []; retry: [] }>()
</script>

<template>
  <section
    v-if="items.length || hasFailed"
    class="card flex flex-col gap-2 rounded-3xl p-[18px] md:p-6"
    data-test="payment-history"
  >
    <h2 class="m-0 text-xl">{{ $t('plan.history.title') }}</h2>
    <ul v-if="items.length" class="m-0 flex list-none flex-col p-0">
      <OwnPaymentLine v-for="payment in items" :key="payment.request_id" :payment="payment" />
    </ul>
    <template v-if="hasFailed">
      <NoteBox kind="alert" warn :text="$t('plan.history.loadFailed')" />
      <button
        type="button"
        class="btn btn-quiet w-fit"
        :disabled="isLoading"
        data-test="payment-history-retry"
        @click="$emit('retry')"
      >
        {{ $t('common.retry') }}
      </button>
    </template>
    <button
      v-else-if="hasMore"
      type="button"
      class="btn btn-quiet w-fit"
      :disabled="isLoading"
      data-test="payment-history-more"
      @click="$emit('more')"
    >
      <BusyLabel :busy="isLoading" :label="$t('plan.history.more')" :busy-label="$t('plan.history.more')" />
    </button>
  </section>
</template>
