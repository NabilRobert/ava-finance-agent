<script setup lang="ts">
// One story on Proses Yosan (boards Activity, DesktopActivity): what kind, its status, the
// channel it came from (ChannelTag), whether the AI answered it (AiTag, D150), who and where, what it came to, its message and grades,
// and when, how long and what it cost.
// On a phone it's a card of two lines (kind and status; who, where and what it came to)
// that opens in place to the rest and the story (RequestStory); on a desktop it's
// a row that picks the story for the panel beside the list, marked while picked. A request
// with a problem sits on a blush wash.
import { Check, ChevronDown, X } from 'lucide-vue-next'
import { computed } from 'vue'
import { hasProblem, type ActivityRequest, type FixTarget } from '@/lib/activity'
import { STATUS_TONES, useRequestFacts } from '@/lib/requestFacts'
import AiTag from './AiTag.vue'
import ChannelTag from './ChannelTag.vue'
import RequestStory from './RequestStory.vue'

const props = defineProps<{
  request: ActivityRequest
  save?: ActivityRequest | null
  tracesUrl: string | null
  isOpen: boolean
}>()
const emit = defineEmits<{ toggle: []; fix: [target: FixTarget] }>()
const { word, outcomeText, where, time, who, whoHandle, latency, cost } = useRequestFacts(props)
// A closed card on a phone keeps to its two lines.
const closedOnPhone = computed(() => (props.isOpen ? '' : 'max-md:hidden'))
</script>

<template>
  <li
    class="flex flex-col gap-3 rounded-[20px] bg-card px-3.5 py-3 text-[13px] shadow-(--shadow-card) md:rounded-none md:border-t md:border-line md:p-0 md:shadow-none md:first:border-t-0"
    :class="[
      hasProblem(request) ? 'bg-[color-mix(in_srgb,var(--color-blush)_16%,var(--card))]' : '',
      isOpen ? 'md:bg-sunk md:shadow-[inset_4px_0_0_var(--color-brand)]' : '',
    ]"
  >
    <button
      type="button"
      class="flex w-full gap-3 text-left md:py-3.5 md:pr-4 md:pl-5"
      :aria-expanded="isOpen"
      data-test="request-row"
      @click="emit('toggle')"
    >
      <!-- Reasons, step names and graders are codes with no space to break at: on a phone
           with larger text they break anywhere rather than widen the page. -->
      <span class="flex min-w-0 flex-1 flex-col gap-1 wraps-anywhere md:gap-[5px]">
        <span class="flex w-full flex-wrap items-center gap-1.5">
          <span class="text-[15px] font-bold">{{ word('kinds', request.kind) }}</span>
          <span class="rounded-[10px] px-2 py-px font-bold" :class="STATUS_TONES[request.status]">{{
            word('statuses', request.status)
          }}</span>
          <ChannelTag :channel="request.channel" />
          <AiTag :group="request.ai_group" />
          <span v-if="request.refusal_reason" class="text-muted">{{ request.refusal_reason }}</span>
          <span v-if="request.cache_hit" class="text-muted">{{ $t('activity.cached') }}</span>
          <span class="font-bold max-md:hidden" data-test="request-who">{{ who }}</span>
          <span v-if="whoHandle" class="text-muted max-md:hidden" data-test="request-handle">{{ whoHandle }}</span>
          <span class="text-muted max-md:hidden">{{ where }}</span>
          <span class="ml-auto text-muted md:hidden">{{ time }}</span>
          <ChevronDown
            class="size-4 text-muted transition-transform duration-(--dur-ui) md:hidden"
            :class="isOpen ? 'rotate-180' : ''"
            aria-hidden="true"
          />
        </span>
        <span class="md:hidden"
          ><b>{{ who }}</b> <span class="text-muted">· {{ where }} · {{ isOpen ? latency : outcomeText }}</span></span
        >
        <span :class="closedOnPhone" data-test="request-outcome">{{ outcomeText }}</span>
        <span v-if="request.details?.message" class="truncate" :class="closedOnPhone" data-test="request-message">{{
          $t('common.quoted', { text: request.details.message })
        }}</span>
        <span
          v-if="request.grades.length"
          class="mt-0.5 flex flex-wrap gap-1"
          :class="closedOnPhone"
          :aria-label="$t('activity.gradersTitle')"
        >
          <span
            v-for="grade in request.grades"
            :key="grade.grader"
            class="flex items-center gap-[3px] rounded-[10px] border px-[7px] py-px text-xs font-semibold"
            :class="grade.passed ? 'border-line text-(--cat-teal-ink)' : 'border-neg text-neg'"
          >
            <component :is="grade.passed ? Check : X" class="size-[11px]" aria-hidden="true" />
            {{ word('graders', grade.grader) }}<template v-if="grade.score !== null"> {{ grade.score }}/5</template>
          </span>
        </span>
      </span>
      <span class="flex flex-col items-end gap-1 whitespace-nowrap text-muted max-md:hidden">
        <span>{{ time }}</span
        ><span class="text-ink">{{ latency }}</span
        ><span>{{ cost }}</span>
      </span>
    </button>
    <RequestStory
      v-if="isOpen"
      class="animate-drop md:hidden"
      :request="request"
      :save="save"
      :traces-url="tracesUrl"
      @fix="emit('fix', $event)"
    />
  </li>
</template>
