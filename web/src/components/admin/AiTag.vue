<script setup lang="ts">
// Whether the AI answered a question (D150), as a small pill beside its channel on Proses
// Yosan and the Logs page: "AI", or "Tanpa AI" with how it was answered instead (a fixed
// answer, small talk, the cache…). Ava puts each question in its group
// (src/ava/activity/ai_groups.py). A question from before Yosan stored its route reads
// "unknown" on a dashed edge, as ChannelTag does, since it was neither. Anything but a
// question (null) has no pill.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { AiGroup } from '@/lib/aiShare'

const props = defineProps<{ group: AiGroup | null }>()
const { t } = useI18n()

const AI_TONE = 'bg-(--cat-pink-tint) text-(--cat-pink-ink)'
const WITHOUT_AI_TONE = 'bg-(--cat-teal-tint) text-(--cat-teal-ink)'
const UNKNOWN_TONE = 'border border-dashed border-line text-muted'

const tone = computed(() => {
  if (props.group === 'ai') return AI_TONE
  return props.group === 'unknown' ? UNKNOWN_TONE : WITHOUT_AI_TONE
})
const label = computed(() => {
  if (props.group === 'ai') return t('activity.ai.tagAi')
  if (props.group === 'unknown' || props.group === null) return t('activity.ai.groups.unknown')
  return t('activity.ai.tagWithout', { group: t(`activity.ai.groups.${props.group}`) })
})
</script>

<template>
  <span
    v-if="group"
    class="inline-flex items-center rounded-[10px] px-2 py-px text-xs font-bold whitespace-nowrap"
    :class="tone"
    :data-test="`ai-tag-${group}`"
    >{{ label }}</span
  >
</template>
