<script setup lang="ts">
// "Ava" set in the serif's italic: the logo for now, until an original mark exists.
defineProps<{ size?: 'sm' | 'md' | 'lg' }>()
const SIZES = { sm: 'text-xl', md: 'text-[26px]', lg: 'text-[32px]' }
</script>

<template>
  <span class="font-semibold tracking-[-0.01em] italic" :class="SIZES[size ?? 'lg']">Ava</span>
</template>
