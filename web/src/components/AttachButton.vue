<script setup lang="ts">
// Attaching a receipt (photo or PDF) to an entry; Ava encrypts and keeps it (D18).
import { ref } from 'vue'
import { postForm } from '@/lib/api'
import type { Entry } from '@/lib/types'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const state = ref<'idle' | 'sending' | 'attached' | 'failed'>('idle')
const LABELS = { idle: '📎', sending: '…', attached: '✓', failed: '!' }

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
  <label class="cursor-pointer text-sm" :title="state === 'failed' ? 'Ava refused that file' : 'Attach a receipt'">
    {{ LABELS[state] }}
    <input type="file" accept="image/*,application/pdf" class="hidden" @change="upload" />
  </label>
</template>
