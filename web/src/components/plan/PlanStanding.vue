<script setup lang="ts">
// The Paket page's first card (D135): which plan the person is on today and how it stands
// (Gratis, the free month, active, ending soon, in grace), then what it has used. The free month
// says until when it runs and that paying now adds after it, so nobody thinks they pay twice.
// All dates and counts come from Ava (GET /api/plan); a chip colour marks what needs acting on.
import { Package } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import { daysLeft, planStanding, type PlanLimits, type PlanStanding, type PlanSummary } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import PlanUsage from './PlanUsage.vue'

const CHIP_COLOURS: Record<PlanStanding, string> = {
  gratis: 'bg-sunk text-muted',
  free_month: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)',
  active: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)',
  ending_soon: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)',
  grace: 'bg-(--cat-red-tint) text-(--cat-red-ink)',
}

const props = defineProps<{ plan: PlanSummary; limits: PlanLimits | null }>()
const { t, locale } = useI18n()
const standing = computed(() => planStanding(props.plan))
const note = computed(() => {
  const date = props.plan.ends_on ? dayWithYear(props.plan.ends_on, locale.value as Lang) : ''
  const days = daysLeft(props.plan) ?? 0
  return t(`plan.standingNote.${standing.value}`, { date, n: days }, days)
})
</script>

<template>
  <section class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6" data-test="plan-standing">
    <div class="flex items-center gap-3">
      <span class="grid size-[42px] shrink-0 place-items-center rounded-full bg-brand text-gold">
        <Package class="size-5" aria-hidden="true" />
      </span>
      <span class="flex min-w-0 flex-1 flex-col items-start gap-1">
        <span class="kicker">{{ $t('plan.compare.yours') }}</span>
        <span class="chip h-auto py-1 text-[13px]" :class="CHIP_COLOURS[standing]" data-test="plan-chip">{{
          $t(`plan.standing.${standing}`)
        }}</span>
      </span>
    </div>
    <p class="m-0 text-[15px] leading-normal" data-test="plan-note">{{ note }}</p>
    <PlanUsage v-if="limits" :summary="plan" :limits="limits" />
  </section>
</template>
