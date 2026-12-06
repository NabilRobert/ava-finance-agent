<script setup lang="ts">
// The ledger's receipt column: "Lihat struk" (a picture, in green) when the entry has one,
// otherwise the paperclip that attaches one.
import { Image } from 'lucide-vue-next'
import type { Entry } from '@/lib/types'
import AttachButton from '@/components/AttachButton.vue'

defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ view: []; attached: [] }>()
</script>

<template>
  <button
    v-if="entry.receipts?.length"
    type="button"
    class="grid size-11 shrink-0 place-items-center rounded-xs text-pos transition-colors duration-(--dur-ui) hover:bg-sunk md:size-9"
    :title="$t('receipt.open')"
    :aria-label="$t('receipt.open')"
    data-test="view-receipt"
    @click="emit('view')"
  >
    <Image class="size-4" aria-hidden="true" />
  </button>
  <AttachButton
    v-else
    :entry="entry"
    :business-id="businessId"
    compact
    class="max-md:size-11 max-md:border-transparent max-md:bg-transparent"
    @attached="emit('attached')"
  />
</template>
