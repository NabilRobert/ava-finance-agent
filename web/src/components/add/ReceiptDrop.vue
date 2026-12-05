<script setup lang="ts">
// Picking a receipt (photo or PDF) before the entry exists: drop it here or choose a
// file. It is attached once the draft is saved.
import { FileUp } from 'lucide-vue-next'
import { ref } from 'vue'

const ACCEPTED = 'image/*,application/pdf'

const file = defineModel<File | null>({ default: null })
const isOver = ref(false)

function dropped(event: DragEvent): void {
  isOver.value = false
  const picked = event.dataTransfer?.files[0]
  if (picked) file.value = picked
}

function chosen(event: Event): void {
  file.value = (event.target as HTMLInputElement).files?.[0] ?? null
}
</script>

<template>
  <label
    class="flex min-h-[60px] cursor-pointer items-center gap-3 rounded-xs border border-dashed border-line px-3.5 py-3 text-[15px] text-muted transition-colors duration-150"
    :class="isOver ? 'bg-sunk' : 'hover:bg-sunk'"
    @dragover.prevent="isOver = true"
    @dragleave="isOver = false"
    @drop.prevent="dropped"
  >
    <FileUp class="size-5 shrink-0 text-brand-ink" aria-hidden="true" />
    <span v-if="file" class="leading-snug text-ink">{{ $t('add.fileReady', { name: file.name }) }}</span>
    <span v-else class="leading-snug"
      >{{ $t('add.dropHint') }} <span class="text-plum-ink">{{ $t('add.chooseFile') }}</span></span
    >
    <input type="file" :accept="ACCEPTED" class="sr-only" @change="chosen" />
  </label>
</template>
