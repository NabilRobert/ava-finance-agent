<script setup lang="ts">
// One story on Proses Yosan: a request and, for a draft, the save that kept it. Closed: when,
// what kind, who (name, or the tag from their id), where (Telegram or the web), what it came
// to in plain words, its message, grades, time and cost. Open: the story in full where it
// may show (RequestDetails), each request's steps (RequestSteps), their ids for chasing a
// bug, and a link to the trace.
import { Check, ChevronDown, ExternalLink, Wrench, X } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  dollars,
  duration,
  hasProblem,
  requestCost,
  traceLink,
  type ActivityRequest,
  fixTarget,
  type FixTarget,
} from '@/lib/activity'
import { outcomeOf } from '@/lib/activityStories'
import { handle } from '@/lib/person'
import { LOCALES } from '@/lib/preferences'
import RequestDetails from './RequestDetails.vue'
import RequestSteps from './RequestSteps.vue'

const STATUS_TONES: Record<string, string> = {
  succeeded: 'bg-mint text-[#0d2b38]',
  failed: 'bg-blush text-[#0d2b38]',
  refused: 'bg-sunk text-plum-ink',
  running: 'bg-sunk text-muted',
}

const props = defineProps<{ request: ActivityRequest; save?: ActivityRequest | null; tracesUrl: string | null }>()
const emit = defineEmits<{ fix: [target: FixTarget] }>()
const { locale, te, t } = useI18n()
const lang = computed(() => locale.value)
const isOpen = ref(false)
const link = computed(() => traceLink(props.tracesUrl, props.request.trace_id))
const fixable = computed(() => fixTarget(props.request))
const outcome = computed(() => outcomeOf({ request: props.request, save: props.save ?? null }))
const who = computed(() => props.request.person?.display_name ?? props.request.who)
const whoHandle = computed(() => handle(props.request.person?.username))
const cost = computed(() => requestCost(props.request) + (props.save ? requestCost(props.save) : 0))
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
          <span class="font-semibold" data-test="request-who">{{ who }}</span>
          <span v-if="whoHandle" class="text-muted" data-test="request-handle">{{ whoHandle }}</span>
          <span class="text-muted"
            >{{ request.for_business ? $t('activity.business') : $t('activity.personal') }}
            <template v-if="request.details?.channel">
              · {{ word('channels', request.details.channel) }}</template
            ></span
          >
        </span>
        <span class="text-sm" data-test="request-outcome"
          >{{ $t(`activity.outcomes.${outcome.key}`)
          }}<template v-if="outcome.detail">: {{ outcome.detail }}</template></span
        >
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
      <span class="text-sm text-muted max-md:hidden">{{ dollars(cost) }}</span>
      <ChevronDown
        class="size-4 text-muted transition-transform duration-(--dur-ui) max-md:hidden"
        :class="isOpen ? 'rotate-180' : ''"
        aria-hidden="true"
      />
    </button>
    <div v-if="isOpen" class="flex flex-col gap-3 px-4 pb-4 animate-drop" data-test="request-steps">
      <RequestDetails v-if="request.details" :details="request.details" />
      <button
        v-if="fixable"
        type="button"
        class="btn btn-quiet w-fit"
        data-test="fix-entry"
        @click="emit('fix', fixable)"
      >
        <Wrench class="size-4" aria-hidden="true" />{{ $t('activity.fix.button') }}
      </button>
      <RequestSteps :request="request" />
      <RequestSteps v-if="save" :request="save" :title="$t('activity.saveSteps')" />
      <p class="m-0 flex flex-col gap-0.5 font-mono text-xs break-all text-muted" data-test="request-ids">
        <span>{{ $t('activity.requestId') }}: {{ request.request_id }}</span>
        <span v-if="save">{{ $t('activity.saveId') }}: {{ save.request_id }}</span>
        <span v-if="request.person">{{ $t('activity.userId') }}: {{ request.person.user_id }}</span>
      </p>
      <a v-if="link" :href="link" target="_blank" rel="noopener" class="mt-1 flex w-fit items-center gap-1.5 text-sm">
        <ExternalLink class="size-3.5" aria-hidden="true" />{{ $t('activity.trace') }}
      </a>
    </div>
  </li>
</template>
