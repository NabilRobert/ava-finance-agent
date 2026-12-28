<script setup lang="ts">
// A small "Salin" beside a value (the Paket page's account number and code message): it says
// "Tersalin" for a moment once copied. When the browser refuses, it stays as it was, and the
// value next to it can still be selected by hand. `label` names what it copies for a screen
// reader ("Salin Nomor rekening").
import { Check, Copy } from 'lucide-vue-next'
import { onBeforeUnmount, ref } from 'vue'
import { copyText } from '@/lib/clipboard'

const COPIED_SHOWN_MS = 2000 // long enough to read "Tersalin"

const props = defineProps<{ text: string; label: string; copiedLabel: string; ariaLabel?: string }>()
const isCopied = ref(false)
let resetTimer: ReturnType<typeof setTimeout> | undefined

async function copy(): Promise<void> {
  if (!(await copyText(props.text))) return
  isCopied.value = true
  clearTimeout(resetTimer)
  resetTimer = setTimeout(() => (isCopied.value = false), COPIED_SHOWN_MS)
}

onBeforeUnmount(() => clearTimeout(resetTimer))
</script>

<template>
  <button type="button" class="btn btn-quiet btn-sm shrink-0" :aria-label="ariaLabel" data-test="copy" @click="copy">
    <Check v-if="isCopied" class="size-4" aria-hidden="true" />
    <Copy v-else class="size-4" aria-hidden="true" />
    <span aria-live="polite">{{ isCopied ? copiedLabel : label }}</span>
  </button>
</template>
