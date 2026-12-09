<script setup lang="ts">
// A story in full on Proses Yosan (boards Activity, DesktopActivity): the request as Yosan
// read it where it may show (RequestDetails), "Perbaiki catatan" for a saved entry, each
// request's steps, their ids for chasing a bug, and a link to the trace. Inside the opened
// card on a phone, the ids shortened beside the trace link; in the story panel on a desktop.
import { ExternalLink, Wrench } from 'lucide-vue-next'
import { computed } from 'vue'
import { fixTarget, traceLink, type ActivityRequest, type FixTarget } from '@/lib/activity'
import RequestDetails from './RequestDetails.vue'
import RequestSteps from './RequestSteps.vue'

const props = defineProps<{ request: ActivityRequest; save?: ActivityRequest | null; tracesUrl: string | null }>()
const emit = defineEmits<{ fix: [target: FixTarget] }>()
const link = computed(() => traceLink(props.tracesUrl, props.request.trace_id))
const fixable = computed(() => fixTarget(props.request))
</script>

<template>
  <div class="flex flex-col gap-3 md:gap-[18px]" data-test="request-steps">
    <RequestDetails v-if="request.details" :details="request.details" />
    <button
      v-if="fixable"
      type="button"
      class="btn btn-sm btn-quiet h-[38px] w-fit md:h-[42px]"
      data-test="fix-entry"
      @click="emit('fix', fixable)"
    >
      <Wrench class="size-4" aria-hidden="true" />{{ $t('activity.fix.button') }}
    </button>
    <RequestSteps :request="request" :title="$t('activity.steps')" />
    <RequestSteps v-if="save" :request="save" :title="$t('activity.saveSteps')" />
    <div
      class="flex items-center justify-between gap-2 border-t border-line pt-2.5 md:flex-col md:items-start md:gap-3 md:pt-3.5"
    >
      <p
        class="m-0 flex min-w-0 flex-col gap-[3px] font-mono text-xs break-all text-muted max-md:truncate"
        data-test="request-ids"
      >
        <span class="max-md:truncate">{{ $t('activity.requestId') }}: {{ request.request_id }}</span>
        <span v-if="save" class="max-md:hidden">{{ $t('activity.saveId') }}: {{ save.request_id }}</span>
        <span v-if="request.person" class="max-md:hidden"
          >{{ $t('activity.userId') }}: {{ request.person.user_id }}</span
        >
      </p>
      <a
        v-if="link"
        :href="link"
        target="_blank"
        rel="noopener"
        class="flex shrink-0 items-center gap-1.5 font-semibold"
      >
        <ExternalLink class="size-3.5" aria-hidden="true" />{{ $t('activity.trace') }}
      </a>
    </div>
  </div>
</template>
