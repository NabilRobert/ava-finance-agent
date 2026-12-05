<script setup lang="ts">
// Attaching a receipt (photo or PDF) to an entry; Ava encrypts and keeps it, and no model
// ever reads it (D18). With `labelled`, the state is written beside the paperclip.
import { Check, LoaderCircle, Paperclip, X } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { postForm } from '@/lib/api'
import type { Entry } from '@/lib/types'

type State = 'idle' | 'sending' | 'attached' | 'refused'

const props = defineProps<{ entry: Entry; businessId: string | null; labelled?: boolean }>()
const state = ref<State>('idle')
const ICONS = { idle: Paperclip, sending: LoaderCircle, attached: Check, refused: X }
const icon = computed(() => ICONS[state.value])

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
    class="inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-xs px-2 text-[15px] text-muted hover:bg-sunk"
    :class="state === 'refused' ? 'text-neg' : state === 'attached' ? 'text-pos' : ''"
    :title="$t(`attach.${state}`)"
  >
    <component :is="icon" class="size-4" :class="state === 'sending' ? 'animate-spin' : ''" aria-hidden="true" />
    <span :class="labelled ? '' : 'sr-only'">{{ $t(`attach.${state}`) }}</span>
    <input type="file" accept="image/*,application/pdf" class="sr-only" @change="upload" />
  </label>
</template>
