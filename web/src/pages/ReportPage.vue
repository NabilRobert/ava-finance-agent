<script setup lang="ts">
// /report#<token> (D97): the code email's "Report it" link. It takes the token off the
// address bar and the history at once, posts it, and thanks: codes to that address are
// paused for a day. A used, expired or made-up token gets the same thanks, as the server
// answers them all alike. Only Yosan being out of reach shows something else, with a retry.
// A second link opened in this same tab changes only the #, so the page stays mounted: it
// watches the # rather than reading it once.
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { reportCode, reportTokenFrom } from '@/lib/codeReport'
import GateNote from '@/components/signin/GateNote.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'

type Stage = 'sending' | 'reported' | 'failed'

const route = useRoute()
const router = useRouter()
const stage = ref<Stage>('sending')
const token = ref('') // kept for a retry once the address bar is clean

async function send(): Promise<void> {
  stage.value = 'sending'
  try {
    await reportCode(token.value)
    stage.value = 'reported'
  } catch {
    stage.value = 'failed'
  }
}

async function reportTokenInAddress(): Promise<void> {
  token.value = reportTokenFrom(route.hash)
  await router.replace({ hash: '' })
  await send()
}

onMounted(() => (route.hash ? reportTokenInAddress() : send()))
watch(
  () => route.hash,
  (hash) => {
    if (hash) void reportTokenInAddress()
  },
)
</script>

<template>
  <WelcomeLayout>
    <GateNote v-if="stage === 'reported'" kind="reported" :text="$t('report.paused')" />
    <GateNote
      v-else-if="stage === 'failed'"
      kind="unreachable"
      :text="$t('common.unreachable')"
      can-retry
      @retry="send"
    />
    <p v-else class="m-0 text-lg text-muted italic" role="status">{{ $t('report.sending') }}</p>
  </WelcomeLayout>
</template>
