<script setup lang="ts">
// The plan questions' line under "How questions were answered" (D150): since which day, how
// many were answered at once, picked from the menu or sent to the AI, then each topic. Its
// own line, never mixed into the share above: its counts are whole days with no person or
// chat (src/ava/activity/plan_question_share.py). Topics show as Ava names them, since the
// list grows with Ava's word files; only "unread" has words of its own.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayHeading } from '@/lib/dates'
import type { Lang } from '@/lib/preferences'
import { planSums, topicRows, UNREAD_TOPIC, type PlanQuestions } from '@/lib/planQuestions'

const props = defineProps<{ plans: PlanQuestions }>()
const { t, locale } = useI18n()

const title = computed(() =>
  t('activity.ai.plans.title', { day: dayHeading(locale.value as Lang, props.plans.since_day) }),
)
const sums = computed(() => planSums(props.plans))
const rows = computed(() => topicRows(props.plans))

function topicName(topic: string): string {
  return topic === UNREAD_TOPIC ? t('activity.ai.plans.unread') : topic
}
</script>

<template>
  <div class="card flex flex-col gap-1.5 rounded-[20px] px-4 py-3 text-[13px] md:text-sm" data-test="plan-questions">
    <p class="m-0 font-semibold">{{ title }}</p>
    <template v-if="rows.length > 0 || sums.menuShown > 0">
      <p class="m-0 tabular-nums" data-test="plan-sums">
        {{ $t('activity.ai.plans.sums', { answered: sums.answered, picked: sums.picked, toModel: sums.toModel }) }}
      </p>
      <p v-if="sums.menuShown > 0" class="m-0 text-muted tabular-nums">
        {{ $t('activity.ai.plans.menuShown', { count: sums.menuShown }) }}
      </p>
      <ul class="m-0 flex list-none flex-col p-0">
        <li
          v-for="row in rows"
          :key="row.topic"
          class="flex flex-wrap items-baseline gap-x-3 border-t border-line py-1.5"
          :data-test="`plan-topic-${row.topic}`"
        >
          <span class="min-w-0 flex-1 break-words font-mono">{{ topicName(row.topic) }}</span>
          <span class="text-muted tabular-nums">
            {{
              $t('activity.ai.plans.topicCounts', { answered: row.answered, picked: row.picked, toModel: row.to_model })
            }}
          </span>
        </li>
      </ul>
    </template>
    <p v-else class="m-0 text-muted" data-test="plan-none">{{ $t('activity.ai.plans.none') }}</p>
    <p class="m-0 text-muted leading-normal">{{ $t('activity.ai.plans.note') }}</p>
  </div>
</template>
