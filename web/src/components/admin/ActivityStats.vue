<script setup lang="ts">
// The dashboard's top row, in the design's stat style: requests, today's spend against
// the cap, the median answer time, the share of grades passed, and the thumbs.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { countWhere, dollars, duration, type Activity } from '@/lib/activity'
import type { Lang } from '@/lib/preferences'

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
  const cap = activity.spend_cap_usd * MICROUSD_PER_USD
  const spentToday = activity.summary.spent_today_microusd
  const note = t('activity.stats.costNote', {
    cap: dollars(cap),
    window: props.windowLabel,
    spent: dollars(activity.summary.cost_microusd),
  })
  return { key: 'cost', value: dollars(spentToday), note, isWarning: spentToday > cap * NEAR_THE_CAP }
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
      value: duration(summary.answer_median_ms, locale.value as Lang),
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
  <div class="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-5" data-test="activity-stats">
    <div v-for="tile in tiles" :key="tile.key" class="flex flex-col gap-0.5">
      <span class="text-sm text-muted">{{ $t(`activity.stats.${tile.key}`) }}</span>
      <span
        class="text-[30px] font-semibold tracking-[-0.01em] md:text-4xl"
        :class="tile.isWarning ? 'text-plum-ink' : 'text-ink'"
        >{{ tile.value }}</span
      >
      <span class="text-sm text-muted">{{ tile.note }}</span>
    </div>
  </div>
</template>
