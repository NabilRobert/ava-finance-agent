<script setup lang="ts">
// /report#<token> (D97): the code email's "Report it" link. It takes the token off the
// address bar and the history at once, then asks what happened. Sending pauses codes to
// that address for a day while the admin looks, and the thanks shows the report's
// reference, which the admin's decision in the owner's Yosan chat names too. A used,
// expired or made-up link says it's gone. A refused card number or Yosan out of reach
// shows under the button, and the form stays to send again. While reports are off the
// page says reporting isn't open.
// A second link opened in this same tab changes only the #, so the page stays mounted: it
// watches the # rather than reading it once.
import { Send } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useBusyAction } from '@/lib/busyAction'
import { reportCode, reportTokenFrom, type CodeReportOutcome } from '@/lib/codeReport'
import { MAX_REPORT_CHARS, isWithinLimit, reportFailure } from '@/lib/reports'
import ReportTextField from '@/components/reports/ReportTextField.vue'
import GateNote from '@/components/signin/GateNote.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const route = useRoute()
const router = useRouter()
const token = ref('') // kept once the address bar is clean
const text = ref('')
const outcome = ref<CodeReportOutcome | null>(null) // null: still writing
const { isBusy, problem, run } = useBusyAction(reportFailure)
const canSend = computed(() => isWithinLimit(text.value, MAX_REPORT_CHARS) && !isBusy.value)

async function send(): Promise<void> {
  if (!canSend.value) return
  await run(async () => {
    outcome.value = await reportCode(token.value, text.value.trim())
  })
}

async function takeTokenFromAddress(): Promise<void> {
  token.value = reportTokenFrom(route.hash)
  outcome.value = null
  await router.replace({ hash: '' })
}

onMounted(() => {
  if (route.hash) void takeTokenFromAddress()
})
watch(
  () => route.hash,
  (hash) => {
    if (hash) void takeTokenFromAddress()
  },
)
</script>

<template>
  <WelcomeLayout compact :head="$t('report.title')">
    <GateNote
      v-if="outcome?.kind === 'reported'"
      kind="reported"
      :title="$t('report.paused')"
      :text="$t('report.reviewNote', { reference: outcome.reference })"
    />
    <GateNote v-else-if="outcome?.kind === 'gone'" kind="gone" :text="$t('report.gone')" />
    <GateNote v-else-if="outcome?.kind === 'off'" kind="reported" :text="$t('report.off')" />
    <form v-else class="flex flex-col gap-4" @submit.prevent="send">
      <ReportTextField
        v-model="text"
        :label="$t('report.textLabel')"
        :placeholder="$t('report.textHint')"
        :limit="MAX_REPORT_CHARS"
      />
      <p class="m-0 text-[13px] leading-[1.45] text-muted">{{ $t('report.privacy') }}</p>
      <ProblemNote v-if="problem" :text="problem" />
      <button type="submit" class="btn btn-primary" :disabled="!canSend" :aria-busy="isBusy" data-test="report-send">
        <Send class="size-[18px]" aria-hidden="true" />
        <BusyLabel :busy="isBusy" :label="$t('report.send')" :busy-label="$t('report.sending')" />
      </button>
    </form>
  </WelcomeLayout>
</template>
