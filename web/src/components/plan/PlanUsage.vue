<script setup lang="ts">
// What the plan has used so far (D135): AI questions in their window (a day on Gratis, a month
// on Pribadi, with Pribadi's daily cap when Ava gives one) and receipt photos this month. Each
// row is a bar with "{used} dari {limit} · sisa {n}" and when it starts again; a full one turns
// gold, so the person sees why Yosan stopped answering by AI.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import type { Allowance, PlanSummary } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'

type Used = NonNullable<PlanSummary['used']>
interface UsageRow {
  key: string
  label: string
  allowance: Allowance
}

const props = defineProps<{ used: Used }>()
const { t, locale } = useI18n()

const rows = computed<UsageRow[]>(() => {
  const questions = props.used.ai_questions
  const questionsLabel = questions.window === 'day' ? t('plan.usage.aiDay') : t('plan.usage.aiMonth')
  const list: UsageRow[] = [{ key: 'ai', label: questionsLabel, allowance: questions }]
  if (props.used.ai_questions_today) {
    list.push({ key: 'ai-today', label: t('plan.usage.aiDay'), allowance: props.used.ai_questions_today })
  }
  list.push({ key: 'receipts', label: t('plan.usage.receipts'), allowance: props.used.receipts })
  return list
})

function leftOf(allowance: Allowance): number {
  return Math.max(0, allowance.limit - allowance.used)
}

function shareUsed(allowance: Allowance): string {
  const share = allowance.limit > 0 ? Math.min(1, allowance.used / allowance.limit) : 1
  return `${Math.round(share * 100)}%`
}

function detail(allowance: Allowance): string {
  const count = t('plan.usage.count', { used: allowance.used, limit: allowance.limit })
  const left = t('plan.usage.left', { n: leftOf(allowance) })
  const resets = t('plan.usage.resets', { date: dayWithYear(allowance.resets_on, locale.value as Lang) })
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
        :aria-valuenow="row.allowance.used"
        aria-valuemin="0"
        :aria-valuemax="row.allowance.limit"
      >
        <span
          class="block h-full rounded-full"
          :class="leftOf(row.allowance) === 0 ? 'bg-gold' : 'bg-brand'"
          :style="{ width: shareUsed(row.allowance) }"
        />
      </span>
      <span class="text-[13px] text-muted">{{ detail(row.allowance) }}</span>
    </div>
  </div>
</template>
