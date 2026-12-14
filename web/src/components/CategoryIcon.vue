<script setup lang="ts">
// A category's round icon (component sheet: EntryRow, EntryTable, Kategori): its icon in the
// category's ink on its tint. 44px in lists, 32px in the desktop table, 40px in the picker.
// The icon wiggles when its row is hovered (interaction.css: .cat-ic). A look given (an asset
// kind's, D61) is drawn instead of the category's.
import { computed } from 'vue'
import { lookOf } from '@/lib/categories'
import type { OwnLook } from '@/lib/ownLists'

const SIZES = { sm: 'size-8 [&>svg]:size-4', md: 'size-11 [&>svg]:size-5', picker: 'size-10 [&>svg]:size-[18px]' }

const props = withDefaults(defineProps<{ category: string | null; size?: keyof typeof SIZES; look?: OwnLook }>(), {
  size: 'md',
  look: undefined,
})
const shown = computed(() => props.look ?? lookOf(props.category))
</script>

<template>
  <span
    class="grid shrink-0 place-items-center rounded-full"
    :class="SIZES[size]"
    :style="{ background: shown.tint, color: shown.ink }"
    aria-hidden="true"
  >
    <component :is="shown.icon" class="cat-ic" />
  </span>
</template>
