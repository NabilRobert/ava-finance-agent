<script setup lang="ts">
// One request's steps on Proses Yosan (boards Activity, DesktopActivity): under a kicker,
// each step with a bar for its share of the time and how long it took; a model's tokens
// and cost, or a failed step's error, sit on a line under its bar.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dollars, duration, type ActivityRequest } from '@/lib/activity'

const MIN_BAR_PERCENT = 2 // a step too quick to measure still shows as a sliver

const props = defineProps<{ request: ActivityRequest; title: string }>()
const { locale, te, t } = useI18n()
const longest = computed(() => Math.max(1, ...props.request.steps.map((step) => step.latency_ms)))

function stepName(key: string): string {
  return te(`activity.stepNames.${key}`) ? t(`activity.stepNames.${key}`) : key
}
</script>

<template>
  <!-- A step without a name in the messages shows its code, which has no space to break at:
       in the fixed first column it breaks anywhere rather than run off a phone's screen. -->
  <div
    class="grid grid-cols-[104px_minmax(0,1fr)_52px] wraps-anywhere items-center gap-x-2.5 gap-y-1.5 md:grid-cols-[120px_minmax(0,1fr)_60px] md:gap-x-3 md:gap-y-1"
    data-test="request-steps-list"
  >
    <span class="kicker col-span-3 mb-1 text-xs!">{{ title }}</span>
    <template v-for="step in request.steps" :key="step.step_id">
      <span :class="step.status === 'failed' ? 'text-neg' : ''"
        >{{ stepName(step.step_kind) }}<template v-if="step.attempt > 1"> ×{{ step.attempt }}</template></span
      >
      <span class="h-2 rounded-[4px] bg-sunk">
        <span
          class="block h-2 rounded-[4px]"
          :class="step.status === 'failed' ? 'bg-neg' : 'bg-brand'"
          :style="{ width: `${Math.max(MIN_BAR_PERCENT, (step.latency_ms / longest) * 100)}%` }"
        />
      </span>
      <span class="text-right text-muted">{{ duration(step.latency_ms, locale) }}</span>
      <span v-if="step.error_type || step.model" class="col-span-2 col-start-2 truncate text-muted">
        <template v-if="step.error_type"
          ><span class="text-neg">{{ step.error_type }}</span
          ><template v-if="step.model"> · </template></template
        >
        <template v-if="step.model"
          >{{ step.model }} · {{ $t('activity.tokens', { input: step.input_tokens, output: step.output_tokens }) }} ·
          {{ dollars(step.estimated_cost_microusd) }}</template
        >
      </span>
    </template>
  </div>
</template>
