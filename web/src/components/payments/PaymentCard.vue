<script setup lang="ts">
// One plan request in the admin's Pembayaran (D136): who, by which chat, the plan, months and
// amount, its state and dates, the reason or the code, the proofs, then the actions its state
// allows. A photo proof opens in a new tab and a PDF downloads: Ava sends both with a
// receipt's safe headers, so neither can run anything in the page.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import { formatMoney } from '@/lib/money'
import { isPhotoProof, proofUrl, whoIs, type PaymentAction, type PaymentItem } from '@/lib/payments'
import type { RequestState } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import PaymentActions from './PaymentActions.vue'

// What needs the admin is gold; what is settled is quiet.
const CHIP_COLOURS: Record<RequestState, string> = {
  waiting_payment: 'bg-sunk text-muted',
  proof_sent: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)',
  rejected: 'bg-(--cat-red-tint) text-(--cat-red-ink)',
  approved: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)',
  active: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)',
  cancelled: 'bg-sunk text-muted',
  undone: 'bg-sunk text-muted',
}

const props = defineProps<{ item: PaymentItem; busy: boolean }>()
defineEmits<{ act: [action: PaymentAction, reason: string] }>()
const { t, locale } = useI18n()

const day = (iso: string): string => dayWithYear(iso.slice(0, 10), locale.value as Lang)

const details = computed<string[]>(() => {
  const { request } = props.item
  const lines = [t('payments.signedUp', { date: day(request.created_at) })]
  if (request.active_until) lines.push(t('payments.activeUntil', { date: day(request.active_until) }))
  if (request.code) lines.push(t('payments.code', { code: request.code }))
  if (request.starts_by) lines.push(t('payments.startsBy', { date: day(request.starts_by) }))
  if (request.reject_reason) lines.push(t('payments.reason', { reason: request.reject_reason }))
  if (request.returned_at) lines.push(t('payments.returnedOn', { date: day(request.returned_at) }))
  if (props.item.plan_now) lines.push(t('payments.planNow', { plan: props.item.plan_now }))
  return lines
})
const proofs = computed(() =>
  props.item.proofs.map((proof, index) => ({
    proof,
    url: proofUrl(props.item.request.request_id, proof),
    label: t(isPhotoProof(proof) ? 'payments.proofPhoto' : 'payments.proofPdf', { n: index + 1 }),
  })),
)
</script>

<template>
  <article class="card flex flex-col gap-3 p-4" :data-test="`payment-${item.request.state}`">
    <header class="flex flex-wrap items-start justify-between gap-2">
      <span class="flex min-w-0 flex-col">
        <span class="font-semibold break-words" data-test="payment-who">{{ whoIs(item) }}</span>
        <span class="text-[13px] text-muted">{{ $t(`payments.channels.${item.channel}`) }}</span>
      </span>
      <span class="chip h-auto py-1 text-[13px]" :class="CHIP_COLOURS[item.request.state]">{{
        $t(`payments.states.${item.request.state}`)
      }}</span>
    </header>
    <p class="m-0 flex flex-wrap items-baseline gap-x-2">
      <span class="font-display text-xl" data-test="payment-amount">{{
        formatMoney(item.request.amount_minor, item.request.currency)
      }}</span>
      <span class="text-sm text-muted"
        ><span class="capitalize">{{ item.request.plan }}</span> ·
        {{ $t('payments.months', { n: item.request.months }, item.request.months) }}</span
      >
    </p>
    <ul class="m-0 flex list-none flex-col gap-1 p-0 text-sm text-muted">
      <li v-for="line in details" :key="line" class="break-words">{{ line }}</li>
    </ul>
    <div class="flex flex-col gap-1.5">
      <span class="kicker">{{ $t('payments.proofs') }}</span>
      <span v-if="proofs.length === 0" class="text-sm text-muted">{{ $t('payments.noProof') }}</span>
      <div v-else class="flex flex-wrap gap-2">
        <a
          v-for="shown in proofs"
          :key="shown.proof.proof_id"
          :href="shown.url"
          target="_blank"
          rel="noopener noreferrer"
          class="btn btn-quiet btn-sm"
          data-test="payment-proof"
          >{{ shown.label }}</a
        >
      </div>
    </div>
    <PaymentActions :item="item" :busy="busy" @act="(action, reason) => $emit('act', action, reason)" />
  </article>
</template>
