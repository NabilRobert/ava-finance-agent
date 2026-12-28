<script setup lang="ts">
// Signing up for Pribadi (D135): how many months (1 to 12), the total from the catalogue's
// price, and one button. Under it, when the person already has Pribadi (the free month or a
// paid period), when the months they pay for start, so nobody thinks they pay twice. Ava fixes
// the amount when the request is made; this total only shows what it will be.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { dayWithYear } from '@/lib/month'
import { MAX_MONTHS, type CatalogPlan, type PlanToday } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import BusyLabel from '../ui/BusyLabel.vue'
import ProblemNote from '../ui/ProblemNote.vue'

const props = defineProps<{ plan: CatalogPlan; today: PlanToday | null; busy: boolean; problem: string }>()
defineEmits<{ 'sign-up': [months: number] }>()
const { t, locale } = useI18n()
const months = ref(1)
const monthChoices = Array.from({ length: MAX_MONTHS }, (_, index) => index + 1)
const total = computed(() => formatMoney(props.plan.price_minor * months.value, props.plan.currency))

// Paying now while Pribadi is on: the new months follow on from its last day.
const startsAfter = computed(() => {
  const today = props.today
  if (!today?.ends_on || today.reason === 'gratis' || today.reason === 'grace') return ''
  const date = dayWithYear(today.ends_on, locale.value as Lang)
  return today.reason === 'free_month'
    ? t('plan.choose.afterFreeMonth', { date })
    : t('plan.choose.afterPaid', { date })
})
</script>

<template>
  <form
    class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6"
    data-test="plan-sign-up"
    @submit.prevent="$emit('sign-up', months)"
  >
    <h2 class="m-0 text-xl">{{ $t('plan.choose.title') }}</h2>
    <label class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('plan.choose.months') }}</span>
      <select v-model.number="months" class="field h-12 bg-page md:h-[46px]" data-test="plan-months">
        <option v-for="choice in monthChoices" :key="choice" :value="choice">
          {{ $t('plan.choose.monthsOption', { n: choice }, choice) }}
        </option>
      </select>
    </label>
    <p class="m-0 flex items-baseline justify-between gap-3">
      <span class="text-sm text-muted">{{ $t('plan.choose.total') }}</span>
      <span class="font-display text-2xl" data-test="plan-total">{{ total }}</span>
    </p>
    <p v-if="startsAfter" class="m-0 text-sm text-muted" data-test="plan-starts-after">{{ startsAfter }}</p>
    <ProblemNote v-if="problem" :text="problem" />
    <button type="submit" class="btn btn-primary w-full md:w-fit" :disabled="busy" data-test="plan-sign-up-button">
      <BusyLabel :busy="busy" :label="$t('plan.choose.signUp')" :busy-label="$t('plan.choose.signingUp')" />
    </button>
  </form>
</template>
