<script setup lang="ts">
// Gratis beside Pribadi (D135), with every limit as Ava's catalogue gives it: the price, the AI
// questions in their window (and Pribadi's daily cap inside its month), receipt photos, members.
// Recording and quick questions have no limit on either, and charts, assets and the Google
// Sheet come with both. The person's own plan is marked. On a phone the two sit side by side
// too, as two narrow columns, so the difference reads at a glance.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import type { CatalogPlan, PlanName } from '@/lib/plan'

interface CompareLine {
  key: string
  label: string
  value: string
}

const props = defineProps<{ catalogue: CatalogPlan[]; current: PlanName | null }>()
const { t } = useI18n()

function questions(plan: CatalogPlan): string {
  const key = plan.question_window === 'day' ? 'plan.compare.aiPerDay' : 'plan.compare.aiPerMonth'
  const allowance = t(key, { n: plan.ai_questions })
  if (plan.ai_questions_a_day === null) return allowance
  return `${allowance}, ${t('plan.compare.aiDailyCap', { n: plan.ai_questions_a_day })}`
}

function linesOf(plan: CatalogPlan): CompareLine[] {
  return [
    { key: 'entries', label: t('plan.compare.entries'), value: t('plan.compare.noLimit') },
    { key: 'ai', label: t('plan.compare.ai'), value: questions(plan) },
    {
      key: 'receipts',
      label: t('plan.compare.receipts'),
      value: t('plan.compare.receiptsPerMonth', { n: plan.receipts_per_month }),
    },
    {
      key: 'members',
      label: t('plan.compare.members'),
      value: t('plan.compare.membersCount', { n: plan.members }, plan.members),
    },
    { key: 'extras', label: t('plan.compare.extras'), value: t('plan.compare.included') },
  ]
}

const columns = computed(() =>
  props.catalogue.map((plan) => ({ plan, price: formatMoney(plan.price_minor, plan.currency), lines: linesOf(plan) })),
)
</script>

<template>
  <section class="flex flex-col gap-2.5 md:gap-3.5" data-test="plan-compare">
    <h2 class="m-0 text-[21px] md:text-[22px]">{{ $t('plan.compare.title') }}</h2>
    <div class="grid grid-cols-2 gap-2.5 md:gap-4">
      <article
        v-for="column in columns"
        :key="column.plan.name"
        class="card flex min-w-0 flex-col gap-3 rounded-3xl p-3.5 md:p-5"
        :class="column.plan.name === current ? 'border-[1.5px] border-brand' : ''"
        :data-test="`compare-${column.plan.name}`"
      >
        <span class="flex flex-col gap-1">
          <span v-if="column.plan.name === current" class="kicker text-brand-ink">{{ $t('plan.compare.yours') }}</span>
          <h3 class="m-0 text-lg capitalize md:text-xl">{{ column.plan.name }}</h3>
          <span class="flex flex-wrap items-baseline gap-x-1.5">
            <span class="font-display text-lg md:text-xl" data-test="compare-price">{{ column.price }}</span>
            <span class="text-[13px] text-muted">{{ $t('plan.compare.perMonth') }}</span>
          </span>
        </span>
        <dl class="m-0 flex flex-col gap-2.5">
          <div v-for="line in column.lines" :key="line.key" class="flex flex-col">
            <dt class="text-[12px] text-muted md:text-[13px]">{{ line.label }}</dt>
            <dd class="m-0 text-[13px] font-semibold md:text-sm" :data-test="`compare-${line.key}`">
              {{ line.value }}
            </dd>
          </div>
        </dl>
      </article>
    </div>
  </section>
</template>
