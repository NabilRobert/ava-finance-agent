<script setup lang="ts">
// A category's round icon (component sheet: EntryRow, EntryTable, Kategori): its icon in the
// category's ink on its tint. 44px in lists, 32px in the desktop table, 40px in the picker.
// The icon wiggles when its row is hovered (interaction.css: .cat-ic).
import { computed } from 'vue'
import { lookOf } from '@/lib/categories'

const SIZES = { sm: 'size-8 [&>svg]:size-4', md: 'size-11 [&>svg]:size-5', picker: 'size-10 [&>svg]:size-[18px]' }

const props = withDefaults(defineProps<{ category: string | null; size?: keyof typeof SIZES }>(), { size: 'md' })
const look = computed(() => lookOf(props.category))
</script>

<template>
  <span
    class="grid shrink-0 place-items-center rounded-full"
    :class="SIZES[size]"
    :style="{ background: look.tint, color: look.ink }"
    aria-hidden="true"
  >
    <component :is="look.icon" class="cat-ic" />
  </span>
</template>
