<script setup lang="ts">
// Sending a proof of payment from the Paket page (D135): one photo or PDF at a time, under the
// receipts' size limits (a file over them is refused here, with the receipts' own words). The
// page sends it and passes back `busy` and `problem`. A failed send keeps the file, so
// "Kirim lagi" sends it again without picking it again: a lost connection mid-upload loses
// nothing, as the request itself stays on Ava's side.
import { Upload } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Lang } from '@/lib/preferences'
import { maxBytesFor, receiptLimits } from '@/lib/receipts'
import FilePick from '../receipts/FilePick.vue'
import BusyLabel from '../ui/BusyLabel.vue'
import ProblemNote from '../ui/ProblemNote.vue'

defineProps<{ busy: boolean; problem: string; canRetry: boolean; label: string }>()
const emit = defineEmits<{ send: [file: File]; retry: [] }>()
const { t, locale } = useI18n()
const tooBig = ref('')

function picked(files: File[]): void {
  const [file] = files
  if (!file) return
  if (file.size > maxBytesFor(file)) {
    tooBig.value = t('receipt.tooBig', receiptLimits(locale.value as Lang))
    return
  }
  tooBig.value = ''
  emit('send', file)
}
</script>

<template>
  <div class="flex flex-col gap-2.5" data-test="proof-upload">
    <ProblemNote v-if="tooBig || problem" :text="tooBig || problem" />
    <div class="flex flex-wrap gap-2.5">
      <button
        v-if="canRetry && problem"
        type="button"
        class="btn btn-primary"
        :disabled="busy"
        data-test="proof-retry"
        @click="$emit('retry')"
      >
        <BusyLabel :busy="busy" :label="$t('plan.proof.retry')" :busy-label="$t('plan.proof.uploading')" />
      </button>
      <FilePick v-if="!busy" class="btn btn-quiet" data-test="proof-pick" @picked="picked">
        <Upload class="size-4" aria-hidden="true" />{{ label }}
      </FilePick>
      <span v-else-if="!(canRetry && problem)" class="btn btn-quiet" aria-disabled="true">
        <BusyLabel :busy="true" :label="label" :busy-label="$t('plan.proof.uploading')" />
      </span>
    </div>
  </div>
</template>
