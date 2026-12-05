<script setup lang="ts">
// Attaching a receipt (photo or PDF) to an entry; Ava encrypts and keeps it, and no model
// ever reads it (D18). The design's four states: a muted paperclip, a spinner while it
// sends (the clip sways), a check once attached (the clip drops on), and a ban if refused.
import { Ban, Check, LoaderCircle, Paperclip } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { postForm } from '@/lib/api'
import type { Entry } from '@/lib/types'

type State = 'idle' | 'sending' | 'attached' | 'refused'
const LOOKS: Record<State, { icon: typeof Paperclip; tone: string }> = {
  idle: { icon: Paperclip, tone: 'text-muted' },
  sending: { icon: LoaderCircle, tone: 'text-brand-ink' },
  attached: { icon: Check, tone: 'text-pos animate-clip' },
  refused: { icon: Ban, tone: 'text-neg' },
}

// compact: 36px in the desktop ledger; otherwise the design's 44px square.
const props = defineProps<{ entry: Entry; businessId: string | null; compact?: boolean }>()
const state = ref<State>('idle')
const look = computed(() => LOOKS[state.value])

async function upload(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  const form = new FormData()
  form.append('entry', JSON.stringify({ ...props.entry, business_id: props.businessId }))
  form.append('file', file)
  state.value = 'sending'
  try {
    await postForm('/api/attachments', form)
    state.value = 'attached'
  } catch {
    state.value = 'refused' // too large, an unsupported type, or Ava refused
  }
}
</script>

<template>
  <label
    class="grid shrink-0 cursor-pointer place-items-center rounded-xs border border-line bg-card transition-colors duration-(--dur-ui) hover:bg-sunk"
    :class="[compact ? 'size-9' : 'size-11', look.tone]"
    :title="state === 'refused' ? $t('attach.refusedNote') : $t(`attach.${state}`)"
  >
    <component :is="look.icon" class="size-4" :class="state === 'sending' ? 'animate-spin' : ''" aria-hidden="true" />
    <span class="sr-only" role="status">{{
      state === 'refused' ? $t('attach.refusedNote') : $t(`attach.${state}`)
    }}</span>
    <input type="file" accept="image/*,application/pdf" class="sr-only" @change="upload" />
  </label>
</template>
