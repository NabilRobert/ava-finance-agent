<script setup lang="ts">
// The viewer's foot: Unduh, and on a phone Bagikan (where the phone can share files) and
// Lihat catatan; then whatever the viewer puts below (what the file is, Ganti, Hapus).
import { Download, FileText, Share2 } from 'lucide-vue-next'
import { computed } from 'vue'
import { isPhoto, receiptUrl } from '@/lib/receipts'
import type { Entry, Receipt } from '@/lib/types'

const props = defineProps<{ entry: Entry; receipt: Receipt; businessId: string | null }>()
const emit = defineEmits<{ edit: [] }>()
// The same name Ava gives the download (src/ava/entries/receipts.py: file_name).
const fileName = computed(() => `struk-${props.entry.occurred_on}.${isPhoto(props.receipt) ? 'webp' : 'pdf'}`)
const canShare = typeof navigator !== 'undefined' && typeof navigator.canShare === 'function'

async function share(): Promise<void> {
  const answer = await fetch(receiptUrl(props.receipt, props.businessId), { credentials: 'same-origin' })
  const file = new File([await answer.blob()], fileName.value, { type: props.receipt.media_type })
  if (navigator.canShare({ files: [file] })) await navigator.share({ files: [file] })
}
</script>

<template>
  <div
    class="flex flex-col gap-3 px-4 pt-3 pb-[34px] max-md:border-t max-md:border-line max-md:bg-card md:px-6 md:pb-6"
  >
    <div class="grid grid-cols-2 gap-2">
      <a
        :href="receiptUrl(receipt, businessId, true)"
        :download="fileName"
        class="btn btn-primary col-span-2 h-[50px] no-underline md:h-12"
        data-test="download"
      >
        <Download class="size-[18px]" aria-hidden="true" />
        <span class="md:hidden">{{ $t('receipt.download') }}</span>
        <span class="max-md:hidden">{{ $t('receipt.downloadNamed', { name: fileName }) }}</span>
      </a>
      <button v-if="canShare" type="button" class="btn btn-quiet h-[46px] md:hidden" @click="share">
        <Share2 class="size-4" aria-hidden="true" />{{ $t('receipt.share') }}
      </button>
      <button
        type="button"
        class="btn btn-quiet h-[46px] md:hidden"
        :class="canShare ? '' : 'col-span-2'"
        @click="emit('edit')"
      >
        <FileText class="size-4" aria-hidden="true" />{{ $t('receipt.showEntry') }}
      </button>
    </div>
    <slot />
  </div>
</template>
