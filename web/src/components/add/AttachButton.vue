<script setup lang="ts">
// Attaching receipts (photos or PDFs, up to five, within lib/receipts.ts's limits) to an entry; Ava encrypts and keeps it, and no model
// ever reads it (D18). The design's four states: a muted paperclip, a spinner while it
// sends (the clip sways), a check once attached (the clip drops on), and a ban if refused.
import { Ban, Check, LoaderCircle, Paperclip } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { attachReceipts, withinLimits } from '@/lib/receipts'
import type { Entry } from '@/lib/types'

type State = 'idle' | 'sending' | 'attached' | 'refused'
const LOOKS: Record<State, { icon: typeof Paperclip; tone: string }> = {
  idle: { icon: Paperclip, tone: 'text-muted' },
  sending: { icon: LoaderCircle, tone: 'text-brand-ink' },
  attached: { icon: Check, tone: 'bg-(--cat-teal-tint) text-(--cat-teal-ink) animate-clip' },
  refused: { icon: Ban, tone: 'bg-(--cat-red-tint) text-neg' },
}

// compact: 36px in the desktop ledger; otherwise the design's 44px square.
const props = defineProps<{ entry: Entry; businessId: string | null; compact?: boolean }>()
const emit = defineEmits<{ attached: [] }>()
const state = ref<State>('idle')
const look = computed(() => LOOKS[state.value])

async function upload(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const kept = withinLimits([...(input.files ?? [])], props.entry.receipts?.length ?? 0)
  input.value = ''
  if (!kept.files.length) {
    if (kept.problem) state.value = 'refused'
    return
  }
  state.value = 'sending'
  try {
    await attachReceipts(props.entry, kept.files, props.businessId)
    state.value = 'attached'
    emit('attached')
  } catch {
    state.value = 'refused' // too large, an unsupported type, or Ava refused
  }
}
</script>

<template>
  <label
    class="grid shrink-0 cursor-pointer place-items-center border border-line bg-card transition-colors duration-(--dur-ui) hover:bg-sunk"
    :class="[compact ? 'size-9 rounded-xl' : 'size-11 rounded-[14px]', look.tone]"
    :title="state === 'refused' ? $t('attach.refusedNote') : $t(`attach.${state}`)"
  >
    <component :is="look.icon" class="size-4" :class="state === 'sending' ? 'animate-spin' : ''" aria-hidden="true" />
    <span class="sr-only" role="status">{{
      state === 'refused' ? $t('attach.refusedNote') : $t(`attach.${state}`)
    }}</span>
    <input type="file" accept="image/*,application/pdf" multiple class="sr-only" @change="upload" />
  </label>
</template>
