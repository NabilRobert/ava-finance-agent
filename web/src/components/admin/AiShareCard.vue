<script setup lang="ts">
// "Yosan at work": how many of the window's questions were answered without the AI, and how
// the rest were answered (D150). Two figures (StatTiles): the questions' share and the
// entries' (a model chose the category only when the word lists didn't), then each group's
// count and part, and a note on what is left out. The figures follow the page's window,
// person and channel; Ava counts them (src/ava/activity/ai_share.py) and lib/aiShare.ts
// does the sums. A window with no question counted shows "—", never 0% or 100%. Under them,
// the plan questions' own line, left out when a person or a chat is picked (PlanQuestionsLine).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { groupPercent, percentWithoutAi, shareSums, type AiGroupCount, type AiShare } from '@/lib/aiShare'
import { percentText as shownPercentText, type ShownPercent } from '@/lib/shares'
import StatTiles, { type StatTile } from '@/components/ui/StatTiles.vue'
import PlanQuestionsLine from '@/components/admin/PlanQuestionsLine.vue'

const NO_VALUE = '—'

const props = defineProps<{ share: AiShare }>()
const { t } = useI18n()

const sums = computed(() => shareSums(props.share))

function percentText(percent: ShownPercent | null): string {
  return percent === null ? NO_VALUE : shownPercentText(percent, t)
}

const tiles = computed<StatTile[]>(() => {
  const { questions, withAi, withoutAiPercent } = sums.value
  const { drafts, drafts_with_ai: draftsWithAi } = props.share
  return [
    {
      key: 'ai-questions',
      label: t('activity.ai.withoutAi'),
      value: percentText(withoutAiPercent),
      note: t('activity.ai.usedNote', { ai: withAi, questions }),
    },
    {
      key: 'ai-entries',
      label: t('activity.ai.entriesWithoutAi'),
      value: percentText(percentWithoutAi(drafts, draftsWithAi)),
      note: t('activity.ai.entriesNote', { withAi: draftsWithAi, drafts }),
    },
  ]
})

// A group's part, or "not counted" for small talk and unknown, which the share leaves out.
function partText(row: AiGroupCount): string {
  if (!row.in_share) return t('activity.ai.notCounted')
  return percentText(groupPercent(row, sums.value.questions))
}

// Every group; "unknown" only when a question is in it.
const rows = computed(() =>
  props.share.groups
    .filter((row) => row.group !== 'unknown' || row.count > 0)
    .map((row) => ({ ...row, part: partText(row) })),
)
</script>

<template>
  <section class="flex flex-col gap-2.5 md:gap-3" data-test="ai-share">
    <h2 class="m-0 text-xl md:text-[22px]">{{ $t('activity.ai.title') }}</h2>
    <StatTiles :tiles="tiles" has-wrapping-notes />
    <ul class="card m-0 flex list-none flex-col rounded-[20px] px-4 py-1.5 text-[13px] md:text-sm">
      <li
        v-for="row in rows"
        :key="row.group"
        class="flex flex-wrap items-baseline gap-x-3 border-t border-line py-2 first:border-t-0"
        :data-test="`ai-group-${row.group}`"
      >
        <span class="min-w-0 flex-1 font-semibold">{{ $t(`activity.ai.groups.${row.group}`) }}</span>
        <span class="font-bold tabular-nums">{{ row.count }}</span>
        <span class="w-[6.5em] text-right text-muted tabular-nums">{{ row.part }}</span>
      </li>
    </ul>
    <p class="m-0 text-[13px] leading-normal text-muted">{{ $t('activity.ai.note') }}</p>
    <PlanQuestionsLine v-if="share.plan_questions" :plans="share.plan_questions" />
  </section>
</template>
