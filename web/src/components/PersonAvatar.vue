<script setup lang="ts">
// A person's initials on a mint circle, as the design draws them: 48px on the link screen,
// 64px on Account (52px on a phone), 32px at the sidebar's foot.
import { initials } from '@/lib/person'

const SIZES = {
  sm: 'size-8 text-[13px]',
  md: 'size-12 text-[17px]',
  lg: 'size-[52px] text-lg md:size-16 md:text-[22px]',
}

withDefaults(defineProps<{ name: string | null | undefined; size?: keyof typeof SIZES }>(), { size: 'md' })
</script>

<template>
  <span
    class="grid shrink-0 place-items-center rounded-full bg-mint font-semibold text-[#0d2b38]"
    :class="SIZES[size]"
    aria-hidden="true"
    >{{ initials(name) }}</span
  >
</template>
