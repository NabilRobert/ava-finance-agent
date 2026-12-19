<script setup lang="ts">
// The edit drawer's receipts: each one with a small preview, what it is, Lihat and Ganti;
// or "Lampirkan struk" when there is none yet.
import { FileText, LoaderCircle, Paperclip } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { failureMessage } from '@/lib/failure'
import {
  MAX_RECEIPTS,
  attachReceipts,
  fileSize,
  isPhoto,
  kindKey,
  receiptUrl,
  replaceReceipt,
  receiptLimits,
  withinLimits,
} from '@/lib/receipts'
import type { Entry, Receipt } from '@/lib/types'
import FilePick from './FilePick.vue'
import ProblemNote from '@/components/ProblemNote.vue'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ view: [index: number]; changed: [] }>()
const { t, locale } = useI18n()
const isSending = ref(false)
const problem = ref('')

const kindOf = (receipt: Receipt): string => t(kindKey(receipt))

async function send(work: () => Promise<void>): Promise<void> {
  isSending.value = true
  problem.value = ''
  try {
    await work()
    emit('changed')
  } catch (error) {
    problem.value = failureMessage(error, 'attach.refusedNote')
  } finally {
    isSending.value = false
  }
}

async function replace(receipt: Receipt, picked: File[]): Promise<void> {
  const kept = withinLimits(picked.slice(0, 1), 0)
  const file = kept.files[0]
  if (!file) {
    problem.value = t(kept.problem || 'attach.refusedNote', receiptLimits(locale.value))
    return
  }
  await send(() => replaceReceipt(props.entry, receipt, file, props.businessId))
}

async function attach(picked: File[]): Promise<void> {
  const kept = withinLimits(picked, props.entry.receipts?.length ?? 0)
  await send(() => attachReceipts(props.entry, kept.files, props.businessId))
  if (kept.problem) problem.value = t(kept.problem, receiptLimits(locale.value))
}
</script>

<template>
  <div class="flex flex-col gap-1.5" :aria-busy="isSending">
    <span class="field-label">{{ $t('receipt.label') }}</span>
    <div
      v-for="(receipt, index) in entry.receipts ?? []"
      :key="receipt.attachment_id"
      class="flex items-center gap-3 rounded-2xl border border-line py-2 pr-3 pl-2"
    >
      <img
        v-if="isPhoto(receipt)"
        :src="receiptUrl(receipt, businessId)"
        alt=""
        class="h-[46px] w-9 shrink-0 rounded-lg object-cover shadow-[inset_0_2px_4px_rgb(0_0_0/0.12)]"
      />
      <span
        v-else
        class="grid h-[46px] w-9 shrink-0 place-items-center rounded-lg bg-sunk text-muted shadow-[inset_0_2px_4px_rgb(0_0_0/0.12)]"
      >
        <FileText class="size-4" aria-hidden="true" />
      </span>
      <span class="flex min-w-0 flex-1 flex-col">
        <span class="text-sm font-semibold">{{ $t('receipt.name', { n: index + 1 }) }}</span>
        <span class="text-[13px] text-muted">{{ kindOf(receipt) }} · {{ fileSize(receipt.size_bytes, locale) }}</span>
      </span>
      <button
        type="button"
        class="h-[34px] rounded-xl bg-sunk px-3 text-sm font-semibold text-plum-ink"
        @click="emit('view', index)"
      >
        {{ $t('receipt.view') }}
      </button>
      <FilePick class="px-2.5 text-sm font-semibold text-plum-ink" @picked="replace(receipt, $event)">{{
        $t('receipt.replace')
      }}</FilePick>
    </div>
    <FilePick
      v-if="(entry.receipts?.length ?? 0) < MAX_RECEIPTS"
      class="flex h-11 items-center gap-2 rounded-[14px] border border-dashed border-(--other) px-3 text-[15px] font-semibold text-muted hover:bg-sunk"
      multiple
      @picked="attach"
    >
      <LoaderCircle v-if="isSending" class="size-4 animate-spin text-brand-ink" aria-hidden="true" />
      <Paperclip v-else class="size-4" aria-hidden="true" />
      {{ isSending ? $t('receipt.working') : entry.receipts?.length ? $t('receipt.add') : $t('receipt.attach') }}
    </FilePick>
    <ProblemNote v-if="problem" :text="problem" />
  </div>
</template>
