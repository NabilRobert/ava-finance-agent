<script setup lang="ts">
// "Pilih kategori" as a bottom sheet (board Kategori): the round-icon grid. Arrow keys move
// the choice; a tap, Enter or Space picks it and closes the sheet. Opens over the edit
// drawer on a phone.
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import SheetHead from '@/components/ui/SheetHead.vue'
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
      <SheetHead :title="$t('edit.pickCategory')" @close="emit('close')" />
      <CategoryGrid v-model="chosen" :categories="categories" :label="$t('common.category')" @picked="pick" />
    </div>
  </OverlayPanel>
</template>
