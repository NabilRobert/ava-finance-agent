<script setup lang="ts">
// What the plan has used so far (D135): AI questions in their window (a day on Gratis, a month
// on Pribadi, with Pribadi's daily cap when Ava gives one) and receipt photos this month. Each
// row is a bar with "{used} dari {limit} · sisa {n}" and when it starts again; a full one turns
// gold, so the person sees why Yosan stopped answering by AI.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import type { PlanLimits, PlanSummary, Use } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'

const PERCENT = 100

// What a count allows today is what it used plus what is left: Ava works that out (after
// Pribadi's 300 a month it is 3 a day, D129), so the page never redoes the rules.
const limitOf = (use: Use): number => use.used + use.left

interface UsageRow {
  key: string
  label: string
  use: Use
}

// `limits` are the person's own plan's, from the same answer's catalogue.
const props = defineProps<{ summary: PlanSummary; limits: PlanLimits }>()
const { t, locale } = useI18n()

const rows = computed<UsageRow[]>(() => {
  const { summary, limits } = props
  const isMonthly = limits.question_window === 'month'
  const questions = {
    key: 'ai',
    label: isMonthly ? t('plan.usage.aiMonth') : t('plan.usage.aiDay'),
    use: summary.questions,
  }
  const today = {
    key: 'ai-today',
    label: t('plan.usage.aiDay'),
    use: summary.questions_today,
  }
  const receipts = {
    key: 'receipts',
    label: t('plan.usage.receipts'),
    use: summary.receipts,
  }
  // On Gratis the window is the day itself, so its daily ceiling would say the same twice.
  return isMonthly ? [questions, today, receipts] : [questions, receipts]
})

function shareUsed(row: UsageRow): string {
  const share = limitOf(row.use) > 0 ? Math.min(1, row.use.used / limitOf(row.use)) : 1
  return `${Math.round(share * PERCENT)}%`
}

function detail(row: UsageRow): string {
  const count = t('plan.usage.count', { used: row.use.used, limit: limitOf(row.use) })
  const left = t('plan.usage.left', { n: row.use.left })
  const resets = t('plan.usage.resets', { date: dayWithYear(row.use.back_on, locale.value as Lang) })
  return `${count} · ${left} · ${resets}`
}
</script>

<template>
  <div class="flex flex-col gap-3" data-test="plan-usage">
    <h3 class="m-0 text-sm font-bold">{{ $t('plan.usage.title') }}</h3>
    <div v-for="row in rows" :key="row.key" class="flex flex-col gap-1.5" :data-test="`usage-${row.key}`">
      <span class="text-sm font-semibold">{{ row.label }}</span>
      <span
        class="h-2 overflow-hidden rounded-full bg-sunk"
        role="meter"
        :aria-label="row.label"
        :aria-valuenow="row.use.used"
        aria-valuemin="0"
        :aria-valuemax="limitOf(row.use)"
      >
        <span
          class="block h-full rounded-full"
          :class="row.use.left === 0 ? 'bg-gold' : 'bg-brand'"
          :style="{ width: shareUsed(row) }"
        />
      </span>
      <span class="text-[13px] text-muted">{{ detail(row) }}</span>
    </div>
  </div>
</template>
