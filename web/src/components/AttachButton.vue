<script setup lang="ts">
// Attaching a receipt (photo or PDF) to an entry; Ava encrypts and keeps it (D18).
import { ref } from 'vue'
import { Paperclip } from 'lucide-vue-next'
import { postForm } from '@/lib/api'
import type { Entry } from '@/lib/types'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const state = ref<'idle' | 'sending' | 'attached' | 'failed'>('idle')
const LABELS = { sending: '…', attached: '✓', failed: '!' }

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
    state.value = 'failed' // too large, an unsupported type, or Ava refused
  }
}
</script>

<template>
  <label
    class="grid size-9 shrink-0 cursor-pointer place-items-center rounded-full text-muted hover:bg-page"
    :title="state === 'failed' ? 'Ava refused that file' : 'Attach a receipt'"
  >
    <Paperclip v-if="state === 'idle'" class="size-4" aria-label="Attach a receipt" />
    <span v-else>{{ LABELS[state] }}</span>
    <input type="file" accept="image/*,application/pdf" class="hidden" @change="upload" />
  </label>
</template>
