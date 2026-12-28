<script setup lang="ts">
// One of the person's payments opened, laid out like a receipt (D135): when they signed up,
// sent the proof and it was decided, the paid days, the plan, length and amount, the code, the
// reason if it was rejected, when the money was returned, then the proofs themselves. A line
// whose fact doesn't exist yet (nothing decided, no code) isn't shown. Everything is Ava's.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { dayWithYear, momentDay } from '@/lib/month'
import { decisionOf, ownProofsBase, type OwnPayment } from '@/lib/ownPayments'
import { lengthText, planTitle } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import ProofLinks from '../payments/ProofLinks.vue'

interface ReceiptLine {
  key: string
  label: string
  value: string
}

const props = defineProps<{ payment: OwnPayment }>()
const { t, locale } = useI18n()
const lang = computed(() => locale.value as Lang)

function datesOf(payment: OwnPayment): ReceiptLine[] {
  const decision = decisionOf(payment.state)
  const lines = [
    { key: 'signedUp', label: t('plan.history.signedUp'), value: momentDay(payment.created_at, lang.value) },
  ]
  if (payment.proof_sent_at)
    lines.push({
      key: 'proofSent',
      label: t('plan.history.proofSent'),
      value: momentDay(payment.proof_sent_at, lang.value),
    })
  if (decision && payment.decided_at)
    lines.push({
      key: 'decided',
      label: t(`plan.history.decided.${decision}`),
      value: momentDay(payment.decided_at, lang.value),
    })
  return lines
}

function termsOf(payment: OwnPayment): ReceiptLine[] {
  const lines: ReceiptLine[] = []
  if (payment.first_day && payment.last_day) {
    const days = { from: dayWithYear(payment.first_day, lang.value), until: dayWithYear(payment.last_day, lang.value) }
    lines.push({ key: 'period', label: t('plan.history.period'), value: t('plan.history.days', days) })
  }
  const planAndLength = { plan: planTitle(payment.plan), length: lengthText(payment.months) }
  lines.push({ key: 'plan', label: t('plan.history.plan'), value: t('plan.history.planAndLength', planAndLength) })
  lines.push({
    key: 'amount',
    label: t('plan.history.amount'),
    value: formatMoney(payment.amount_minor, payment.currency),
  })
  return lines
}

function outcomeOf(payment: OwnPayment): ReceiptLine[] {
  const lines: ReceiptLine[] = []
  if (payment.code) lines.push({ key: 'code', label: t('plan.history.code'), value: payment.code })
  if (payment.reject_reason)
    lines.push({ key: 'reason', label: t('plan.history.reason'), value: payment.reject_reason })
  if (payment.returned_at)
    lines.push({
      key: 'returned',
      label: t('plan.history.returned'),
      value: momentDay(payment.returned_at, lang.value),
    })
  return lines
}

const lines = computed(() => [...datesOf(props.payment), ...termsOf(props.payment), ...outcomeOf(props.payment)])
</script>

<template>
  <dl
    class="m-0 flex w-full max-w-xl flex-col gap-2.5 rounded-2xl bg-sunk p-3.5 text-sm"
    data-test="own-payment-receipt"
  >
    <div v-for="line in lines" :key="line.key" class="flex flex-wrap justify-between gap-x-3 gap-y-0.5">
      <dt class="text-muted">{{ line.label }}</dt>
      <dd class="m-0 text-right font-semibold break-words" :data-test="`receipt-${line.key}`">{{ line.value }}</dd>
    </div>
    <div class="flex flex-col gap-1.5 border-t border-line pt-2.5">
      <dt class="text-muted">{{ $t('plan.history.proofs') }}</dt>
      <dd class="m-0">
        <ProofLinks
          :proofs="payment.proofs"
          :base="ownProofsBase(payment.request_id)"
          :removed="payment.proofs_removed"
        />
      </dd>
    </div>
  </dl>
</template>
