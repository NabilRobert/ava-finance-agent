<script setup lang="ts">
// An entry's category as a button: on a desktop it opens the menu under the chip, on a
// phone the sheet from the bottom. Either one reports the moved entry.
import { defineAsyncComponent, ref } from 'vue'
import type { Entry } from '@/lib/types'
import CategoryChip from './CategoryChip.vue'
import CategoryMenu from './CategoryMenu.vue'

// Loaded when first shown (opened on demand), so the page itself loads less.
const CategorySheet = defineAsyncComponent(() => import('./CategorySheet.vue'))

const DESKTOP = '(min-width: 768px)'

defineProps<{ entry: Entry; businessId: string | null; small?: boolean; cell?: 'desktop' | 'phone' }>()
const emit = defineEmits<{ changed: [entry: Entry] }>()
const open = ref<'menu' | 'sheet' | null>(null)

function toggle(): void {
  if (open.value) {
    open.value = null
    return
  }
  open.value = (window.matchMedia?.(DESKTOP).matches ?? true) ? 'menu' : 'sheet'
}

function changed(entry: Entry): void {
  open.value = null
  emit('changed', entry)
}
</script>

<template>
  <span class="relative flex w-full min-w-0">
    <button
      type="button"
      class="flex max-w-full min-w-0 rounded-xl text-left"
      :aria-label="$t('move.open', { name: entry.transaction_name })"
      :aria-expanded="open !== null"
      data-test="category-cell"
      @click="toggle"
    >
      <CategoryChip :entry="entry" :small="small" :cell="cell" />
    </button>
    <CategoryMenu
      v-if="open === 'menu'"
      :entry="entry"
      :business-id="businessId"
      @changed="changed"
      @close="open = null"
    />
    <CategorySheet
      v-if="open === 'sheet'"
      :entry="entry"
      :business-id="businessId"
      @changed="changed"
      @close="open = null"
    />
  </span>
</template>
