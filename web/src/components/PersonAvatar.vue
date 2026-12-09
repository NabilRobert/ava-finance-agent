<script setup lang="ts">
// A person's initials on a gold circle, as the design draws them: 36px in the sidebar,
// 40px in lists, 44px on Home's header, 56px on Account. The text is the theme's dark
// ink in light and dark alike (the contrast check: cream on gold fails).
import { initials } from '@/lib/person'

const SIZES = {
  sm: 'size-9 text-[13px]',
  row: 'size-10 text-sm', // a list row's icon size (More)
  md: 'size-11 text-[15px]',
  lg: 'size-14 text-[19px]',
}

withDefaults(defineProps<{ name: string | null | undefined; size?: keyof typeof SIZES }>(), { size: 'md' })
</script>

<template>
  <span
    class="grid shrink-0 place-items-center rounded-full bg-gold font-bold text-on-gold"
    :class="SIZES[size]"
    aria-hidden="true"
    >{{ initials(name) }}</span
  >
</template>
