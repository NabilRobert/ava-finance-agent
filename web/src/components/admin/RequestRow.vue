<script setup lang="ts">
// One request on the dashboard: when, what kind, for whom (a short tag), how it ended, how
// long and what it cost, its grades as ticks and crosses, and a link to its trace. Open,
// it lists its steps with a bar for each step's share of the time, and the request in full
// where it may show (RequestDetails); closed, such a request shows its message in a line.
import { Check, ChevronDown, ExternalLink, X } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { dollars, duration, hasProblem, requestCost, traceLink, type ActivityRequest } from '@/lib/activity'
import { LOCALES } from '@/lib/preferences'
import RequestDetails from './RequestDetails.vue'

const STATUS_TONES: Record<string, string> = {
  succeeded: 'bg-mint text-[#0d2b38]',
  failed: 'bg-blush text-[#0d2b38]',
  refused: 'bg-sunk text-plum-ink',
  running: 'bg-sunk text-muted',
}

const props = defineProps<{ request: ActivityRequest; tracesUrl: string | null }>()
const { locale, te, t } = useI18n()
const lang = computed(() => locale.value)
const isOpen = ref(false)
const link = computed(() => traceLink(props.tracesUrl, props.request.trace_id))
const longest = computed(() => Math.max(1, ...props.request.steps.map((step) => step.latency_ms)))
const time = computed(() =>
  new Date(props.request.started_at).toLocaleString(LOCALES[lang.value], {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  }),
)

// A name the dictionary doesn't know yet (a new step or grader) shows as it's stored.
function word(group: string, key: string): string {
  return te(`activity.${group}.${key}`) ? t(`activity.${group}.${key}`) : key
}
</script>

<template>
  <li
    class="border-t border-line"
    :class="hasProblem(request) ? 'bg-[color-mix(in_srgb,var(--color-blush)_8%,transparent)]' : ''"
  >
    <button
      type="button"
      class="grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 px-4 py-3 text-left md:grid-cols-[110px_80px_minmax(0,1fr)_80px_80px_20px]"
      :aria-expanded="isOpen"
      data-test="request-row"
      @click="isOpen = !isOpen"
    >
      <span class="text-sm text-muted">{{ time }}</span>
      <span class="font-semibold max-md:justify-self-end">{{ word('kinds', request.kind) }}</span>
      <span class="flex min-w-0 flex-col gap-1.5 max-md:col-span-2">
        <span class="flex min-w-0 flex-wrap items-center gap-1.5 text-sm">
          <span class="rounded-xs px-1.5 py-px text-[13px]" :class="STATUS_TONES[request.status]">{{
            word('statuses', request.status)
          }}</span>
          <span v-if="request.refusal_reason" class="text-muted">{{ request.refusal_reason }}</span>
          <span v-if="request.cache_hit" class="text-muted">{{ $t('activity.cached') }}</span>
          <span class="text-muted"
            >{{ request.for_business ? $t('activity.business') : $t('activity.personal') }}
            <template v-if="request.who">· {{ request.who }}</template></span
          >
        </span>
        <span v-if="request.details?.message" class="truncate text-sm" data-test="request-message"
          >“{{ request.details.message }}”</span
        >
        <span v-if="request.grades.length" class="flex flex-wrap gap-1" :aria-label="$t('activity.gradersTitle')">
          <span
            v-for="grade in request.grades"
            :key="grade.grader"
            class="flex items-center gap-1 rounded-xs border px-1.5 py-px text-xs"
            :class="grade.passed ? 'border-line text-pos' : 'border-neg text-neg'"
            :title="word('graders', grade.grader)"
          >
            <component :is="grade.passed ? Check : X" class="size-3" aria-hidden="true" />
            {{ word('graders', grade.grader) }}<template v-if="grade.score !== null"> {{ grade.score }}/5</template>
          </span>
        </span>
      </span>
      <span class="text-sm max-md:hidden">{{ duration(request.latency_ms, lang) }}</span>
      <span class="text-sm text-muted max-md:hidden">{{ dollars(requestCost(request)) }}</span>
      <ChevronDown
        class="size-4 text-muted transition-transform duration-(--dur-ui) max-md:hidden"
        :class="isOpen ? 'rotate-180' : ''"
        aria-hidden="true"
      />
    </button>
    <div v-if="isOpen" class="flex flex-col gap-1.5 px-4 pb-4 animate-drop" data-test="request-steps">
      <RequestDetails v-if="request.details" class="mb-1.5" :details="request.details" />
      <div
        v-for="step in request.steps"
        :key="step.step_id"
        class="grid grid-cols-[120px_minmax(0,1fr)_70px] items-center gap-3 text-sm md:grid-cols-[150px_minmax(0,1fr)_80px_220px]"
      >
        <span :class="step.status === 'failed' ? 'text-neg' : ''"
          >{{ word('stepNames', step.step_kind)
          }}<template v-if="step.attempt > 1"> ×{{ step.attempt }}</template></span
        >
        <span class="h-2 rounded-xs bg-sunk">
          <span
            class="block h-2 rounded-xs"
            :class="step.status === 'failed' ? 'bg-neg' : 'bg-brand'"
            :style="{ width: `${Math.max(2, (step.latency_ms / longest) * 100)}%` }"
          />
        </span>
        <span class="text-right text-muted">{{ duration(step.latency_ms, lang) }}</span>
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
      <a v-if="link" :href="link" target="_blank" rel="noopener" class="mt-1 flex w-fit items-center gap-1.5 text-sm">
        <ExternalLink class="size-3.5" aria-hidden="true" />{{ $t('activity.trace') }}
      </a>
    </div>
  </li>
</template>
