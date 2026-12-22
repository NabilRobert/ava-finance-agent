<script setup lang="ts">
// The ledger's receipt column (component sheet: EntryTable): "Lihat struk", a picture on the
// teal tint, when the entry has one; otherwise the paperclip that attaches one. Both are
// 36px squares with a 12px radius; the labels name the entry.
import { Image } from 'lucide-vue-next'
import type { Entry } from '@/lib/types'
import AttachButton from '@/components/add/AttachButton.vue'

defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ view: []; attached: [] }>()
</script>

<template>
  <button
    v-if="entry.receipts?.length"
    type="button"
    class="grid size-9 shrink-0 place-items-center rounded-xl bg-(--cat-teal-tint) text-(--cat-teal-ink)"
    :title="$t('receipt.open')"
    :aria-label="$t('receipt.openFor', { name: entry.transaction_name })"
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
    class="max-md:border-transparent max-md:bg-transparent"
    @attached="emit('attached')"
  />
</template>
