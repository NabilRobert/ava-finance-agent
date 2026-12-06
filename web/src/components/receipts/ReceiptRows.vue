<script setup lang="ts">
// The edit drawer's receipts: each one with a small preview, what it is, Lihat and Ganti;
// or "Lampirkan struk" when there is none yet.
import { FileText, LoaderCircle, Paperclip } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { failureMessage } from '@/lib/failure'
import type { Lang } from '@/lib/preferences'
import { attachReceipt, fileSize, isPhoto, receiptUrl, replaceReceipt } from '@/lib/receipts'
import type { Entry, Receipt } from '@/lib/types'
import FilePick from './FilePick.vue'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ view: [index: number]; changed: [] }>()
const { t, locale } = useI18n()
const isSending = ref(false)
const problem = ref('')

function kindOf(receipt: Receipt): string {
  return isPhoto(receipt) ? t('receipt.photo') : t('receipt.pdf')
}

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

const replace = (receipt: Receipt, file: File): Promise<void> =>
  send(() => replaceReceipt(props.entry, receipt, file, props.businessId))
const attach = (file: File): Promise<void> => send(() => attachReceipt(props.entry, file, props.businessId))
</script>

<template>
  <div class="flex flex-col gap-1.5" :aria-busy="isSending">
    <span class="text-sm text-muted">{{ $t('receipt.label') }}</span>
    <div
      v-for="(receipt, index) in entry.receipts ?? []"
      :key="receipt.attachment_id"
      class="flex items-center gap-3 rounded-xs border border-line p-2.5"
    >
      <img
        v-if="isPhoto(receipt)"
        :src="receiptUrl(receipt, businessId)"
        alt=""
        class="h-11 w-[34px] shrink-0 border border-line object-cover"
      />
      <span v-else class="grid h-11 w-[34px] shrink-0 place-items-center border border-line bg-[#fbfaf7] text-muted">
        <FileText class="size-4" aria-hidden="true" />
      </span>
      <span class="flex min-w-0 flex-1 flex-col text-sm">
        <span>{{ $t('receipt.name', { n: index + 1 }) }}</span>
        <span class="text-muted">{{ kindOf(receipt) }} · {{ fileSize(receipt.size_bytes, locale as Lang) }}</span>
      </span>
      <button type="button" class="text-sm text-plum-ink" @click="emit('view', index)">{{ $t('receipt.view') }}</button>
      <FilePick class="text-sm text-plum-ink" @picked="replace(receipt, $event)">{{ $t('receipt.replace') }}</FilePick>
    </div>
    <FilePick
      class="flex h-11 items-center gap-2 rounded-xs border border-dashed border-line px-3 text-[15px] text-muted hover:bg-sunk"
      @picked="attach"
    >
      <LoaderCircle v-if="isSending" class="size-4 animate-spin text-brand-ink" aria-hidden="true" />
      <Paperclip v-else class="size-4" aria-hidden="true" />
      {{ isSending ? $t('receipt.working') : entry.receipts?.length ? $t('receipt.add') : $t('receipt.attach') }}
    </FilePick>
    <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
  </div>
</template>
