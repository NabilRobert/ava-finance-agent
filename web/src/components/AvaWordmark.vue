<script setup lang="ts">
// The kite beside "Ava" in the serif's italic, the way the design sets it: a printer's
// mark beside a masthead. Sizes from the design: phone header, sidebar, sign-in panel
// (which grows from the phone size to the desktop size).
import AvaKite from './AvaKite.vue'

type Size = 'md' | 'lg' | 'hero'
const SIZES: Record<Size, { row: string; kite: string; text: string }> = {
  md: { row: 'gap-2', kite: 'w-11', text: 'text-[26px]' },
  lg: { row: 'gap-2.5', kite: 'w-[52px]', text: 'text-[32px]' },
  hero: { row: 'gap-2.5 md:gap-3.5', kite: 'w-[52px] md:w-[72px]', text: 'text-[28px] md:text-4xl' },
}

const props = withDefaults(defineProps<{ size?: Size }>(), { size: 'lg' })
const look = SIZES[props.size]
</script>

<template>
  <span class="inline-flex items-center" :class="look.row">
    <AvaKite :class="look.kite" />
    <span lang="en" class="font-semibold tracking-[-0.01em] italic" :class="look.text">Yosan</span>
  </span>
</template>
