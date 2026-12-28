<script setup lang="ts">
// Signing up for Pribadi (D135), under Pilihan paket's two plans (PlanCompare's `offer`), not
// in a column of its own: Ava's lengths (1 bulan, 3 bulan, 6 bulan, 1 tahun) to tap, each
// with its price, the first chosen, and one button. Ava fixes the amount when the request
// is made; the page shows Ava's figures and does no sums. Someone whose plan still runs (paid,
// or the free month) extends instead: the title and button say Perpanjang, and pressing it
// asks first, with until when the plan runs and the days the new length would give. Nothing
// is opened before Ya, perpanjang. Gratis and the grace sign up with no question.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { dayWithYear } from '@/lib/month'
import { lengthText, type LengthChoice, type PlanToday } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import BusyLabel from '../ui/BusyLabel.vue'
import ConfirmBox from '../ui/ConfirmBox.vue'
import ProblemNote from '../ui/ProblemNote.vue'
import LengthPicker from './LengthPicker.vue'

const props = defineProps<{ choices: LengthChoice[]; today: PlanToday; busy: boolean; problem: string }>()
const emit = defineEmits<{ 'sign-up': [months: number] }>()
const { t, locale } = useI18n()
const months = ref(props.choices[0]?.months ?? 0)
const isAsking = ref(false)
const chosen = computed(() => props.choices.find((choice) => choice.months === months.value) ?? null)
const day = (iso: string): string => dayWithYear(iso, locale.value as Lang)
// Only a plan that still runs has an end to extend from; the grace signs up as new.
const runsUntil = computed(() => {
  const { reason, ends_on: endsOn } = props.today
  return (reason === 'paid' || reason === 'free_month') && endsOn ? endsOn : null
})
const words = computed(() => (runsUntil.value ? 'extend' : 'signUp'))
// Under the lengths, so nobody thinks they pay twice: the new months follow on from the end.
const startsAfter = computed(() => {
  if (!runsUntil.value) return ''
  const key = props.today.reason === 'free_month' ? 'plan.choose.afterFreeMonth' : 'plan.choose.afterPaid'
  return t(key, { date: day(runsUntil.value) })
})

const question = computed(() => {
  if (!runsUntil.value) return ''
  const key = props.today.reason === 'free_month' ? 'plan.extend.freeMonth' : 'plan.extend.paid'
  return t(key, { day: day(runsUntil.value) })
})
const newDays = computed(() => {
  const choice = chosen.value
  if (!choice?.first_day || !choice.ends_on) return ''
  return t('plan.extend.days', {
    length: lengthText(choice.months),
    from: day(choice.first_day),
    until: day(choice.ends_on),
  })
})

function submitted(): void {
  if (runsUntil.value) isAsking.value = true
  else emit('sign-up', months.value)
}

function confirmed(): void {
  isAsking.value = false
  emit('sign-up', months.value)
}
</script>

<template>
  <form
    class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6"
    data-test="plan-sign-up"
    @submit.prevent="submitted"
  >
    <h3 class="m-0 text-xl">{{ $t(`plan.choose.${words}.title`) }}</h3>
    <LengthPicker v-model="months" :choices="choices" />
    <p v-if="chosen" class="m-0 flex flex-wrap items-baseline justify-between gap-x-3">
      <span class="text-sm text-muted">{{ $t('plan.choose.total') }}</span>
      <span class="plain-figure text-2xl" data-test="plan-total">{{
        formatMoney(chosen.amount_minor, chosen.currency)
      }}</span>
    </p>
    <p v-if="startsAfter" class="m-0 text-sm text-muted" data-test="plan-starts-after">{{ startsAfter }}</p>
    <ProblemNote v-if="problem" :text="problem" />
    <ConfirmBox
      v-if="isAsking"
      tone="go"
      :message="question"
      :confirm-label="$t('plan.extend.yes')"
      :busy="busy"
      @confirm="confirmed"
      @cancel="isAsking = false"
    >
      <p v-if="newDays" class="m-0 text-sm" data-test="plan-extend-days">{{ newDays }}</p>
    </ConfirmBox>
    <button
      v-else
      type="submit"
      class="btn btn-primary w-full md:w-fit"
      :disabled="busy || !chosen"
      data-test="plan-sign-up-button"
    >
      <BusyLabel
        :busy="busy"
        :label="$t(`plan.choose.${words}.button`)"
        :busy-label="$t(`plan.choose.${words}.busy`)"
      />
    </button>
  </form>
</template>
