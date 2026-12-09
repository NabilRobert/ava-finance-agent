<script setup lang="ts">
// "Pilih kategori" as a bottom sheet (board Kategori): the round-icon grid. Arrow keys move
// the choice; a tap, Enter or Space picks it and closes the sheet. Opens over the edit
// drawer on a phone.
import { X } from 'lucide-vue-next'
import OverlayPanel from '@/components/OverlayPanel.vue'
import CategoryGrid from './CategoryGrid.vue'

defineProps<{ categories: string[] }>()
const chosen = defineModel<string>({ required: true })
const emit = defineEmits<{ close: [] }>()

function pick(): void {
  emit('close')
}
</script>

<template>
  <OverlayPanel kind="sheet" :label="$t('edit.pickCategory')" @close="emit('close')">
    <div class="flex flex-col gap-4 px-5 pt-2.5 pb-[34px]">
      <span class="h-1 w-10 self-center rounded-sm bg-(--other)" aria-hidden="true" />
      <div class="flex items-center justify-between gap-3">
        <h2 class="m-0 text-[22px]">{{ $t('edit.pickCategory') }}</h2>
        <button
          type="button"
          class="grid size-11 shrink-0 place-items-center rounded-full bg-sunk"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </div>
      <CategoryGrid v-model="chosen" :categories="categories" :label="$t('common.category')" @picked="pick" />
    </div>
  </OverlayPanel>
</template>
