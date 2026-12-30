<script setup lang="ts">
// What a plan has and costs (D135, D160), as Ava's catalogue gives it: the price, the AI
// questions in their window (and the daily cap inside a month), and receipt photos. Recording
// and quick questions have no limit, and charts, assets and the Google Sheet are included.
// The `offer` slot sits right under it: the page puts the lengths and Daftar there.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import type { PlanOffer } from '@/lib/plan'

interface OfferLine {
  key: string
  label: string
  value: string
}

const props = defineProps<{ plans: PlanOffer[] }>()
const { t } = useI18n()

function questions(limits: PlanOffer['limits']): string {
  if (limits.question_window === 'day') return t('plan.offer.aiPerDay', { n: limits.ai_questions })
  const allowance = t('plan.offer.aiPerMonth', { n: limits.ai_questions })
  const daily = t('plan.offer.aiDailyCap', { n: limits.ai_questions_per_day })
  if (limits.ai_questions_a_day_after === 0) return `${allowance}, ${daily}`
  return `${allowance}, ${daily}, ${t('plan.offer.aiAfter', { n: limits.ai_questions_a_day_after })}`
}

function linesOf(plan: PlanOffer): OfferLine[] {
  return [
    { key: 'entries', label: t('plan.offer.entries'), value: t('plan.offer.noLimit') },
    { key: 'ai', label: t('plan.offer.ai'), value: questions(plan.limits) },
    {
      key: 'receipts',
      label: t('plan.offer.receipts'),
      value: t('plan.offer.receiptsPerMonth', { n: plan.limits.receipts_per_month }),
    },
    { key: 'extras', label: t('plan.offer.extras'), value: t('plan.offer.included') },
  ]
}

const cards = computed(() =>
  props.plans.map((plan) => ({ plan, price: formatMoney(plan.price_minor, plan.currency), lines: linesOf(plan) })),
)
</script>

<template>
  <section class="flex flex-col gap-2.5 md:gap-3.5" data-test="plan-offers">
    <h2 class="m-0 text-[21px] md:text-[22px]">{{ $t('plan.offer.title') }}</h2>
    <article
      v-for="card in cards"
      :key="card.plan.name"
      class="card flex min-w-0 flex-col gap-3.5 rounded-3xl p-[18px] md:p-6"
      :data-test="`offer-${card.plan.name}`"
    >
      <span class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 class="m-0 text-lg capitalize md:text-xl">{{ card.plan.name }}</h3>
        <span class="flex flex-wrap items-baseline gap-x-1.5">
          <span class="plain-figure text-lg md:text-xl" data-test="offer-price">{{ card.price }}</span>
          <span class="text-[13px] text-muted">{{ $t('plan.offer.perMonth') }}</span>
        </span>
      </span>
      <dl class="m-0 grid grid-cols-2 gap-x-4 gap-y-3">
        <div v-for="line in card.lines" :key="line.key" class="flex min-w-0 flex-col">
          <dt class="text-[13px] text-muted">{{ line.label }}</dt>
          <dd class="m-0 text-sm font-semibold" :data-test="`offer-${line.key}`">{{ line.value }}</dd>
        </div>
      </dl>
    </article>
    <slot name="offer" />
  </section>
</template>
