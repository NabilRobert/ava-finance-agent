<script setup lang="ts">
// The kite beside "Yosan" in the theme's wordmark face (style.css: wordmark). Sizes from
// the design: a page header, the sidebar, the sign-in panel (phone size up to desktop).
import AvaKite from './AvaKite.vue'

type Size = 'md' | 'lg' | 'hero'
const SIZES: Record<Size, { row: string; kite: string; text: string }> = {
  md: { row: 'gap-1.5', kite: 'w-[60px]', text: 'text-[22px]' },
  lg: { row: 'gap-2', kite: 'w-[72px]', text: 'text-[26px]' },
  hero: { row: 'gap-2 md:gap-3', kite: 'w-[72px] md:w-24', text: 'text-[26px] md:text-[34px]' },
}

const props = withDefaults(defineProps<{ size?: Size }>(), { size: 'lg' })
const look = SIZES[props.size]
</script>

<template>
  <span class="inline-flex items-center" :class="look.row">
    <AvaKite :class="look.kite" />
    <span lang="en" class="wordmark leading-none" :class="look.text">Yosan</span>
  </span>
</template>
