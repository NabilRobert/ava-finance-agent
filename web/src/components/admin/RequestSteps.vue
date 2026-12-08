<script setup lang="ts">
// One request's steps on Proses Yosan: each step with a bar for its share of the time,
// how long it took, and its error or its model, tokens and cost.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dollars, duration, type ActivityRequest } from '@/lib/activity'

const props = defineProps<{ request: ActivityRequest; title?: string }>()
const { locale, te, t } = useI18n()
const longest = computed(() => Math.max(1, ...props.request.steps.map((step) => step.latency_ms)))

function stepName(key: string): string {
  return te(`activity.stepNames.${key}`) ? t(`activity.stepNames.${key}`) : key
}
</script>

<template>
  <div class="flex flex-col gap-1.5" data-test="request-steps-list">
    <span v-if="title" class="text-[13px] tracking-[0.06em] text-muted uppercase">{{ title }}</span>
    <div
      v-for="step in request.steps"
      :key="step.step_id"
      class="grid grid-cols-[120px_minmax(0,1fr)_70px] items-center gap-3 text-sm md:grid-cols-[150px_minmax(0,1fr)_80px_220px]"
    >
      <span :class="step.status === 'failed' ? 'text-neg' : ''"
        >{{ stepName(step.step_kind) }}<template v-if="step.attempt > 1"> ×{{ step.attempt }}</template></span
      >
      <span class="h-2 rounded-xs bg-sunk">
        <span
          class="block h-2 rounded-xs"
          :class="step.status === 'failed' ? 'bg-neg' : 'bg-brand'"
          :style="{ width: `${Math.max(2, (step.latency_ms / longest) * 100)}%` }"
        />
      </span>
      <span class="text-right text-muted">{{ duration(step.latency_ms, locale) }}</span>
      <span class="truncate text-muted max-md:col-span-3">
        <template v-if="step.error_type"
          ><span class="text-neg">{{ step.error_type }}</span> ·
        </template>
        <template v-if="step.model"
          >{{ step.model }} · {{ $t('activity.tokens', { input: step.input_tokens, output: step.output_tokens }) }} ·
          {{ dollars(step.estimated_cost_microusd) }}</template
        >
      </span>
    </div>
  </div>
</template>
