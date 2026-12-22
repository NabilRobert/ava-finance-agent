<script setup lang="ts">
// Proses Yosan over the window, on the admin's dashboard (board DesktopAdmin: "Proses Yosan ·
// 7 hari"): requests, today's spend against the cap, the median answer time, the share of
// grades passed and the thumbs, three across in a card, each figure in the display face and
// in the accent colour when it needs a look. The `default` slot is the grid's last cell
// (the board's link to Proses Yosan).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { countWhere, dollars, duration, type Activity } from '@/lib/activity'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'

const MICROUSD_PER_USD = 1_000_000
const NEAR_THE_CAP = 0.8 // today's spend turns plum past 80% of the cap

const props = defineProps<{ activity: Activity; windowLabel: string }>()
const { t, locale } = useI18n()

interface Tile {
  key: string
  value: string
  note: string
  isWarning: boolean
}

function requestsTile(activity: Activity): Tile {
  const failed = countWhere(activity.summary, 'failed')
  const refused = countWhere(activity.summary, 'refused')
  const note = t('activity.stats.requestsNote', { failed, refused })
  return { key: 'requests', value: String(countWhere(activity.summary)), note, isWarning: failed > 0 }
}

function costTile(activity: Activity): Tile {
  const cap = activity.monthly_budget_usd * MICROUSD_PER_USD
  const spentThisMonth = activity.summary.spent_this_month_microusd
  const note = t('activity.stats.costNote', {
    cap: dollars(cap),
    window: props.windowLabel,
    spent: dollars(activity.summary.cost_microusd),
  })
  return { key: 'cost', value: dollars(spentThisMonth), note, isWarning: spentThisMonth > cap * NEAR_THE_CAP }
}

function gradesTile(activity: Activity): Tile {
  const graded = activity.summary.grades.reduce((sum, rate) => sum + rate.graded, 0)
  const passed = activity.summary.grades.reduce((sum, rate) => sum + rate.passed, 0)
  const value = graded ? `${Math.round((passed / graded) * 100)}%` : '—'
  const note = t('activity.stats.gradesNote', { passed, graded })
  return { key: 'grades', value, note, isWarning: passed < graded }
}

const tiles = computed<Tile[]>(() => {
  const summary = props.activity.summary
  return [
    requestsTile(props.activity),
    costTile(props.activity),
    {
      key: 'median',
      value: duration(summary.answer_median_ms, locale.value),
      note: t('activity.stats.medianNote', { hits: summary.cache_hits, asks: summary.asks }),
      isWarning: false,
    },
    gradesTile(props.activity),
    {
      key: 'feedback',
      value: `${summary.feedback.up ?? 0} / ${summary.feedback.down ?? 0}`,
      note: t('activity.stats.feedbackNote'),
      isWarning: false,
    },
  ]
})
</script>

<template>
  <div
    class="card grid grid-cols-2 gap-x-5 gap-y-[22px] rounded-[22px] px-6 py-[22px] text-[13px] text-muted lg:grid-cols-3"
    data-test="activity-stats"
  >
    <div v-for="tile in tiles" :key="tile.key" class="@container flex min-w-0 flex-col gap-0.5">
      <span>{{ $t(`activity.stats.${tile.key}`) }}</span>
      <OdometerAmount
        class="font-display text-[30px] leading-tight whitespace-nowrap"
        :class="tile.isWarning ? 'text-plum-ink' : 'text-ink'"
        :text="tile.value"
      />
      <span>{{ tile.note }}</span>
    </div>
    <slot />
  </div>
</template>
