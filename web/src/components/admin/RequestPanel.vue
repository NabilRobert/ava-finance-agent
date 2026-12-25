<script setup lang="ts">
// The picked story beside the list on a desktop (board DesktopActivity): a brand header with
// its status and channel (ChannelTag), when, how long and what it cost, what kind and what it
// came to, and who and where; then the story in full (RequestStory). It stays in view while
// the list scrolls.
import type { ActivityRequest, FixTarget } from '@/lib/activity'
import { STATUS_TONES, useRequestFacts } from '@/lib/requestFacts'
import ChannelTag from './ChannelTag.vue'
import RequestStory from './RequestStory.vue'

const props = defineProps<{ request: ActivityRequest; save?: ActivityRequest | null; tracesUrl: string | null }>()
const emit = defineEmits<{ fix: [target: FixTarget] }>()
const { word, outcomeText, where, time, who, whoHandle, latency, cost } = useRequestFacts(props)
</script>

<template>
  <section class="card sticky top-6 overflow-hidden rounded-3xl text-[13px]" data-test="request-panel">
    <header class="flex flex-col gap-1.5 bg-pattern-brand px-[22px] py-5 text-on-brand">
      <span class="flex flex-wrap items-center gap-2 text-on-brand-muted">
        <span class="rounded-[10px] px-[9px] py-0.5 font-bold" :class="STATUS_TONES[request.status]">{{
          word('statuses', request.status)
        }}</span>
        <ChannelTag :channel="request.channel" />
        {{ time }} · {{ latency }} · {{ cost }}
      </span>
      <h2 class="m-0 text-[22px]">{{ word('kinds', request.kind) }} · {{ outcomeText }}</h2>
      <span class="text-sm text-on-brand-muted"
        ><b class="text-on-brand">{{ who }}</b
        ><template v-if="whoHandle"> {{ whoHandle }}</template> · {{ where }}</span
      >
    </header>
    <RequestStory
      class="px-[22px] py-5"
      :request="request"
      :save="save"
      :traces-url="tracesUrl"
      @fix="emit('fix', $event)"
    />
  </section>
</template>
