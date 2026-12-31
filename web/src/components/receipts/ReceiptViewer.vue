<script setup lang="ts">
// An entry's receipts, one at a time: a drawer on a desktop (tabs, zoom, Unduh, Ganti,
// Hapus), the whole screen on a phone (board ReceiptViewer: the entry's category icon and a
// count pill up top, the photo in an inset frame, swipe or the dots, Unduh, Bagikan, Lihat
// catatan).
// Only the owner opens them, and Ava never reads them (D18, D32).
import { ArrowLeft, FileText, Image, Lock, Plus, X } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { receiptFailureMessage } from '@/lib/failure'
import { formatMoney } from '@/lib/money'
import { localIsoDate, shortDate } from '@/lib/month'
import {
  MAX_RECEIPTS,
  attachReceipts,
  deleteReceipt,
  fileSize,
  isPhoto,
  kindKey,
  replaceReceipt,
  receiptLimits,
  withinLimits,
} from '@/lib/receipts'
import type { Entry, Receipt } from '@/lib/types'
import CategoryIcon from '@/components/categories/CategoryIcon.vue'
import ConfirmBox from '@/components/ui/ConfirmBox.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import FilePick from './FilePick.vue'
import ReceiptPreview from './ReceiptPreview.vue'
import ReceiptSave from './ReceiptSave.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const SWIPE_PIXELS = 40

const props = withDefaults(defineProps<{ entry: Entry; businessId: string | null; start?: number }>(), { start: 0 })
const emit = defineEmits<{ close: []; changed: []; edit: [] }>()
const { t, locale } = useI18n()
const lang = computed(() => locale.value)
const receipts = computed(() => props.entry.receipts ?? [])
const index = ref(props.start)
const shown = computed<Receipt | undefined>(() => receipts.value[Math.min(index.value, receipts.value.length - 1)])
const isConfirming = ref(false)
const isSending = ref(false)
const problem = ref('')
let touchStartX = 0

// After a delete or a replace the list is reloaded; stay within it, and close when empty.
watch(receipts, (now) => {
  if (!now.length) emit('close')
  index.value = Math.min(index.value, Math.max(0, now.length - 1))
})

const kindOf = (receipt: Receipt): string => t(kindKey(receipt))

async function send(work: () => Promise<void>): Promise<void> {
  isSending.value = true
  problem.value = ''
  try {
    await work()
    isConfirming.value = false
    emit('changed')
  } catch (error) {
    problem.value = receiptFailureMessage(error)
  } finally {
    isSending.value = false
  }
}

async function add(picked: File[]): Promise<void> {
  const kept = withinLimits(picked, receipts.value.length)
  await send(() => attachReceipts(props.entry, kept.files, props.businessId))
  if (kept.problem) problem.value = t(kept.problem, receiptLimits(lang.value))
}

async function replace(receipt: Receipt, picked: File[]): Promise<void> {
  const file = withinLimits(picked.slice(0, 1), 0).files[0]
  if (!file) {
    problem.value = t('receipt.tooBig', receiptLimits(lang.value))
    return
  }
  await send(() => replaceReceipt(props.entry, receipt, file, props.businessId))
}
const remove = (receipt: Receipt): Promise<void> => send(() => deleteReceipt(receipt, props.businessId))

function swiped(event: TouchEvent): void {
  const distance = (event.changedTouches[0]?.clientX ?? touchStartX) - touchStartX
  if (Math.abs(distance) < SWIPE_PIXELS) return
  const next = index.value + (distance < 0 ? 1 : -1)
  index.value = Math.min(receipts.value.length - 1, Math.max(0, next))
}
</script>

<template>
  <OverlayPanel
    :label="$t('receipt.kicker', { n: receipts.length })"
    width="md:w-[480px]"
    tone="bg-card"
    top="top-10"
    @close="emit('close')"
  >
    <div v-if="shown" class="flex min-h-full flex-col">
      <!-- On a phone with larger text the count wraps to its own line (the name's 7rem basis
           runs out first), so the name isn't cut to its first letter. -->
      <header
        class="flex items-center gap-2 pt-2.5 pr-4 pb-3 pl-2 max-md:flex-wrap md:items-start md:gap-3 md:px-6 md:pt-6 md:pb-4"
      >
        <button
          type="button"
          class="grid size-11 shrink-0 place-items-center md:hidden"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <ArrowLeft class="size-5" aria-hidden="true" />
        </button>
        <CategoryIcon class="md:hidden" :category="entry.category" size="picker" />
        <div class="flex min-w-0 flex-1 flex-col max-md:basis-28 md:gap-0.5">
          <span class="kicker max-md:hidden">{{ $t('receipt.kicker', { n: receipts.length }) }}</span>
          <span class="truncate text-lg font-bold md:text-[26px] md:font-semibold">{{ entry.transaction_name }}</span>
          <span class="text-[13px] text-muted md:text-[15px]"
            >{{ entry.category ?? t('move.noCategory') }} · {{ shortDate(entry.occurred_on, lang) }} ·
            {{ formatMoney(entry.amount_minor, entry.currency) }}</span
          >
        </div>
        <span class="ml-auto shrink-0 rounded-xl bg-sunk px-2.5 py-[5px] text-xs font-bold text-muted md:hidden">{{
          $t('receipt.kicker', { n: receipts.length })
        }}</span>
        <button
          type="button"
          class="-mt-1.5 -mr-2.5 grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-sunk max-md:hidden"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </header>
      <div class="flex gap-1.5 px-6 pb-3.5 max-md:hidden" role="tablist" :aria-label="$t('receipt.label')">
        <button
          v-for="(receipt, at) in receipts"
          :key="receipt.attachment_id"
          type="button"
          role="tab"
          class="flex h-10 items-center gap-2 rounded-xl px-3 text-sm whitespace-nowrap"
          :class="at === index ? 'border-2 border-brand-ink' : 'border border-line text-muted hover:bg-sunk'"
          :aria-selected="at === index"
          @click="index = at"
        >
          <component :is="isPhoto(receipt) ? Image : FileText" class="size-[15px]" aria-hidden="true" />
          {{ $t('receipt.name', { n: at + 1 }) }}
        </button>
        <FilePick
          v-if="receipts.length < MAX_RECEIPTS"
          multiple
          class="grid size-10 place-items-center rounded-xl border border-dashed border-line text-muted hover:bg-sunk"
          :title="$t('receipt.add')"
          @picked="add"
        >
          <Plus class="size-4" aria-hidden="true" /><span class="sr-only">{{ $t('receipt.add') }}</span>
        </FilePick>
      </div>
      <div
        class="flex min-h-0 flex-1 flex-col px-4 md:px-6"
        @touchstart.passive="touchStartX = $event.touches[0]?.clientX ?? 0"
        @touchend="swiped"
      >
        <ReceiptPreview :receipt="shown" :business-id="businessId" />
      </div>
      <div
        v-if="receipts.length > 1"
        class="flex items-center justify-center gap-2 py-3 text-[13px] text-muted md:hidden"
      >
        <button
          v-for="(receipt, at) in receipts"
          :key="receipt.attachment_id"
          type="button"
          class="h-1 rounded-xl"
          :class="at === index ? 'w-[18px] bg-ink' : 'w-1.5 bg-line'"
          :aria-label="$t('receipt.name', { n: at + 1 })"
          @click="index = at"
        />
        <span class="ml-1.5">{{
          $t('receipt.position', { kind: kindOf(shown), n: index + 1, total: receipts.length })
        }}</span>
      </div>
      <ReceiptSave :entry="entry" :receipt="shown" :business-id="businessId" @edit="emit('edit')">
        <ConfirmBox
          v-if="isConfirming"
          :message="$t('receipt.confirmDelete')"
          :confirm-label="$t('receipt.delete')"
          :busy="isSending"
          @confirm="remove(shown)"
          @cancel="isConfirming = false"
        />
        <div v-else class="flex items-center justify-between gap-3 text-sm text-muted">
          <span>{{
            $t('receipt.meta', {
              kind: kindOf(shown),
              size: fileSize(shown.size_bytes, lang),
              date: shortDate(localIsoDate(new Date(shown.created_at)), lang),
            })
          }}</span>
          <span class="flex gap-3.5">
            <FilePick class="text-plum-ink" @picked="replace(shown, $event)">{{ $t('receipt.replace') }}</FilePick>
            <button type="button" class="text-neg" data-test="delete-receipt" @click="isConfirming = true">
              {{ $t('receipt.delete') }}
            </button>
          </span>
        </div>
        <ProblemNote v-if="problem" :text="problem" />
        <span class="flex items-center gap-2 text-[13px] text-muted">
          <Lock class="size-3.5 shrink-0" aria-hidden="true" />{{
            businessId ? $t('receipt.onlyMembers') : $t('receipt.onlyYou')
          }}
        </span>
      </ReceiptSave>
    </div>
  </OverlayPanel>
</template>
