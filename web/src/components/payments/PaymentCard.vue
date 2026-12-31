<script setup lang="ts">
// One plan request in the admin's Pembayaran (D136): who, by which chat, how to
// reach them (D153), the plan, months and
// amount, its state and dates, the reason, the proofs, then the actions its state
// allows. An active request's badge says where its paid days stand (Aktif, Mulai {date},
// Berakhir), so Semua's list reads at a glance. The proofs are ProofLinks, shared with the
// person's own history.
import { shownNameLine } from '@/lib/shownNames'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear, momentDay } from '@/lib/month'
import { formatMoney } from '@/lib/money'
import { adminProofsBase, type PaymentAction, type PaymentItem, type Standing } from '@/lib/payments'
import { lengthText, planTitle, type RequestState } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import PayerContact from './PayerContact.vue'
import PaymentActions from './PaymentActions.vue'
import ProofLinks from './ProofLinks.vue'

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

// Days paid for, running or to come, look like an active plan; days past are settled.
const STANDING_COLOURS: Record<Standing, string> = {
  active: CHIP_COLOURS.active,
  upcoming: CHIP_COLOURS.active,
  ended: 'bg-sunk text-muted',
}

const props = defineProps<{ item: PaymentItem; busy: boolean }>()
defineEmits<{ act: [action: PaymentAction, reason: string] }>()
const { t, locale } = useI18n()

// first_day, active_until and starts_by are days; the times are moments, whose day is the reader's.
const day = (isoDate: string): string => dayWithYear(isoDate, locale.value as Lang)
const dayOf = (moment: string): string => momentDay(moment, locale.value as Lang)

// Ava gives every active request its first paid day; without one, "Mulai" would have no date,
// so the badge says only that it is active.
function standingWords(standing: Standing, firstDay: string | null): string {
  if (standing !== 'upcoming') return t(`payments.standing.${standing}`)
  return firstDay ? t('payments.standing.upcoming', { date: day(firstDay) }) : t('payments.states.active')
}

const badge = computed(() => {
  const { request, standing } = props.item
  if (request.state !== 'active' || standing === null) {
    return { text: t(`payments.states.${request.state}`), colours: CHIP_COLOURS[request.state] }
  }
  return { text: standingWords(standing, request.first_day), colours: STANDING_COLOURS[standing] }
})

const details = computed<string[]>(() => {
  const { request } = props.item
  const lines = [t('payments.signedUp', { date: dayOf(request.created_at) })]
  if (request.active_until) lines.push(t('payments.activeUntil', { date: day(request.active_until) }))
  if (request.starts_by) lines.push(t('payments.startsBy', { date: day(request.starts_by) }))
  if (request.reject_reason) lines.push(t('payments.reason', { reason: request.reject_reason }))
  if (request.returned_at) lines.push(t('payments.returnedOn', { date: dayOf(request.returned_at) }))
  if (props.item.plan_now) lines.push(t('payments.planNow', { plan: planTitle(props.item.plan_now) }))
  return lines
})
</script>

<template>
  <article class="card flex flex-col gap-3 p-4" :data-test="`payment-${item.request.state}`">
    <header class="flex flex-wrap items-start justify-between gap-2">
      <span class="flex min-w-0 flex-col">
        <span class="font-semibold break-words" data-test="payment-who">{{ shownNameLine(item) }}</span>
        <span class="text-[13px] text-muted">{{ $t(`payments.channels.${item.channel}`) }}</span>
        <PayerContact class="mt-1.5" :number="item.contact_number" />
      </span>
      <span class="chip h-auto py-1 text-[13px]" :class="badge.colours" data-test="payment-badge">{{
        badge.text
      }}</span>
    </header>
    <p class="m-0 flex flex-wrap items-baseline gap-x-2">
      <span class="plain-figure text-xl" data-test="payment-amount">{{
        formatMoney(item.request.amount_minor, item.request.currency)
      }}</span>
      <span class="text-sm text-muted">{{ planTitle(item.request.plan) }} · {{ lengthText(item.request.months) }}</span>
    </p>
    <ul class="m-0 flex list-none flex-col gap-1 p-0 text-sm text-muted">
      <li v-for="line in details" :key="line" class="break-words">{{ line }}</li>
    </ul>
    <div class="flex flex-col gap-1.5">
      <span class="kicker">{{ $t('payments.proofs') }}</span>
      <ProofLinks :proofs="item.proofs" :base="adminProofsBase(item.request.request_id)" />
    </div>
    <PaymentActions :item="item" :busy="busy" @act="(action, reason) => $emit('act', action, reason)" />
  </article>
</template>
