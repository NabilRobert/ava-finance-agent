<script setup lang="ts">
// Ava's round avatar beside its answers: the kite in white on the brand colour, with the
// design's double ring. Sizes from the design: 30px in a phone chat, 40px in a desktop
// chat, 44px in the phone header, 64px on the empty page.
import AvaKite from '@/components/brand/AvaKite.vue'

type Size = 'chat' | 'header' | 'large'
const SIZES: Record<Size, { ring: string; kite: string }> = {
  chat: { ring: 'size-[30px] md:size-10', kite: 'w-[21px] md:w-7' },
  header: { ring: 'size-11', kite: 'w-[30px]' },
  large: { ring: 'size-14 md:size-16', kite: 'w-[38px] md:w-11' },
}

const props = withDefaults(defineProps<{ size?: Size }>(), { size: 'chat' })
const look = SIZES[props.size]
</script>

<template>
  <span
    class="grid shrink-0 place-items-center rounded-full bg-brand text-on-brand shadow-[0_0_0_3px_var(--page),0_0_0_4px_var(--line)]"
    :class="look.ring"
    role="img"
    aria-label="Yosan"
  >
    <AvaKite :class="look.kite" />
  </span>
</template>
