<script setup lang="ts">
// One line of the person's Riwayat pembayaran (D135): the day they signed up, the length, the
// amount and a badge for how it stands. FoldToggle opens it into its receipt, which stays in
// the page (v-show) so the toggle always names it.
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { dayWithYear, momentDay } from '@/lib/month'
import { badgeOf, type OwnPayment, type PaymentBadge } from '@/lib/ownPayments'
import { lengthText } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import FoldToggle from '../ui/FoldToggle.vue'
import OwnPaymentReceipt from './OwnPaymentReceipt.vue'

// Days paid for, running or to come, look like an active plan; what needs nothing more is quiet.
const BADGE_COLOURS: Record<PaymentBadge['kind'], string> = {
  active: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)',
  starts: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)',
  checking: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)',
  waiting: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)',
  rejected: 'bg-(--cat-red-tint) text-(--cat-red-ink)',
  ended: 'bg-sunk text-muted',
  returned: 'bg-sunk text-muted',
  cancelled: 'bg-sunk text-muted',
}

const props = defineProps<{ payment: OwnPayment }>()
const { t, locale } = useI18n()
const isOpen = ref(false)
const receiptId = useId()
const lang = computed(() => locale.value as Lang)
const summary = computed(() =>
  t('plan.history.line', {
    date: momentDay(props.payment.created_at, lang.value),
    length: lengthText(props.payment.months),
    amount: formatMoney(props.payment.amount_minor, props.payment.currency),
  }),
)
const badge = computed(() => {
  const shown = badgeOf(props.payment)
  const date = shown.kind === 'starts' ? dayWithYear(shown.date, lang.value) : ''
  return { text: t(`plan.history.badges.${shown.kind}`, { date }), colours: BADGE_COLOURS[shown.kind] }
})
</script>

<template>
  <li class="flex flex-col gap-2.5 border-b border-line py-3 last:border-b-0" data-test="own-payment">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <FoldToggle v-model="isOpen" :label="summary" :controls="receiptId" data-test="own-payment-toggle" />
      <span class="chip h-auto py-1 text-[13px]" :class="badge.colours" data-test="own-payment-badge">{{
        badge.text
      }}</span>
    </div>
    <OwnPaymentReceipt v-show="isOpen" :id="receiptId" :payment="payment" />
  </li>
</template>
