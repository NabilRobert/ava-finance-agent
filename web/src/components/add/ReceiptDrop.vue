<script setup lang="ts">
// Picking receipts (photos or PDFs) before the entry exists: drop them here or choose
// them, up to five, within lib/receipts.ts's limits. They are attached once the draft is saved.
import { FileUp } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { receiptLimits, withinLimits } from '@/lib/receipts'

const ACCEPTED = 'image/*,application/pdf'

const { locale } = useI18n()
const files = defineModel<File[]>({ default: () => [] })
const isOver = ref(false)
const problem = ref('')

function add(picked: FileList | null | undefined): void {
  const kept = withinLimits([...files.value, ...(picked ?? [])], 0)
  files.value = kept.files
  problem.value = kept.problem
}

function dropped(event: DragEvent): void {
  isOver.value = false
  add(event.dataTransfer?.files)
}

function chosen(event: Event): void {
  const input = event.target as HTMLInputElement
  add(input.files)
  input.value = ''
}
</script>

<template>
  <label
    class="flex min-h-16 cursor-pointer items-center gap-3 rounded-[18px] border-2 border-dashed border-(--other) bg-page px-4 py-3 text-[15px] text-muted transition-colors duration-150"
    :class="isOver ? 'bg-sunk' : 'hover:bg-sunk'"
    @dragover.prevent="isOver = true"
    @dragleave="isOver = false"
    @drop.prevent="dropped"
  >
    <FileUp class="size-5 shrink-0 text-brand-ink" aria-hidden="true" />
    <span class="flex flex-col leading-snug">
      <span v-if="files.length === 1" class="text-ink">{{ $t('add.fileReady', { name: files[0]?.name }) }}</span>
      <span v-else-if="files.length" class="text-ink">{{ $t('receipt.ready', { n: files.length }) }}</span>
      <span v-else
        >{{ $t('add.dropHint') }} <span class="font-semibold text-plum-ink">{{ $t('add.chooseFile') }}</span></span
      >
      <span v-if="problem" class="text-sm text-neg" role="alert">{{ $t(problem, receiptLimits(locale)) }}</span>
    </span>
    <input type="file" :accept="ACCEPTED" multiple class="sr-only" @change="chosen" />
  </label>
</template>
