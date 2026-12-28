<script setup lang="ts">
// Sending a proof of payment from the Paket page (D135): one photo or PDF at a time, under the
// receipts' size limits (a file over them is refused at picking, with the receipts' own words,
// before any question). A picked file is never sent at once: ProofCheck shows it and asks if
// it's the right one, and only "Ya, kirim" emits it. The page sends it and passes back `busy`
// and `problem`. A failed send keeps the file on screen, so "Kirim lagi" sends it again
// without asking again: a lost connection mid-upload loses nothing, as the request itself
// stays on Ava's side. The check always sends the file it shows: after Ganti file the new
// one is asked about as any first pick, never the one that failed (bug 181). Once a send
// succeeds, the check closes and its preview is freed.
import { Upload } from 'lucide-vue-next'
import { computed, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useFilePreview } from '@/lib/filePreview'
import type { Lang } from '@/lib/preferences'
import { maxBytesFor, receiptLimits } from '@/lib/receipts'
import FilePick from '../receipts/FilePick.vue'
import BusyLabel from '../ui/BusyLabel.vue'
import ProblemNote from '../ui/ProblemNote.vue'
import ProofCheck from './ProofCheck.vue'

const props = defineProps<{
  busy: boolean
  problem: string
  canRetry: boolean // the page still holds a file whose send failed
  label: string
  forWhat: string // "For Rp120.000, 3 months.": what the proof pays for, in words
}>()
const emit = defineEmits<{ send: [file: File]; retry: [] }>()
const { t, locale } = useI18n()
const tooBig = ref('')
const chosen = useFilePreview()
const sentFile = shallowRef<File | null>(null) // the file of the last send; a failure is its
// The page's problem and Kirim lagi are about the file last sent, not one picked since.
const isSentFile = computed(() => chosen.file.value !== null && chosen.file.value === sentFile.value)

function picked(files: File[]): void {
  const [file] = files
  if (!file) return
  if (file.size > maxBytesFor(file)) {
    tooBig.value = t('receipt.tooBig', receiptLimits(locale.value as Lang))
    return
  }
  tooBig.value = ''
  chosen.show(file)
}

function send(): void {
  const file = chosen.file.value
  if (!file) return
  sentFile.value = file
  emit('send', file)
}

// A send finished and the page holds nothing to retry: it went through, so the check closes.
watch(
  () => props.busy,
  (isBusy, wasBusy) => {
    if (wasBusy && !isBusy && !props.canRetry) chosen.clear()
  },
)
</script>

<template>
  <div class="flex flex-col gap-2.5" data-test="proof-upload">
    <ProblemNote v-if="tooBig" :text="tooBig" />
    <ProofCheck
      v-if="chosen.file.value"
      :file="chosen.file.value"
      :url="chosen.url.value"
      :is-pdf="chosen.isPdf.value"
      :for-what="forWhat"
      :busy="busy"
      :problem="isSentFile ? problem : ''"
      :has-failed="isSentFile && canRetry && problem !== ''"
      @yes="send"
      @retry="send"
      @change="picked"
      @cancel="chosen.clear()"
    />
    <template v-else>
      <ProblemNote v-if="problem" :text="problem" />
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
    </template>
  </div>
</template>
