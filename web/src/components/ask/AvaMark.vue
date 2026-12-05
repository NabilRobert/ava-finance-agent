<script setup lang="ts">
// Ava's round avatar beside its answers: the kite in white on the brand colour, with the
// design's double ring. Sizes from the design: 40px in the chat, 64px on the empty page.
import AvaKite from '@/components/AvaKite.vue'

defineProps<{ large?: boolean }>()
</script>

<template>
  <span
    class="grid shrink-0 place-items-center rounded-full bg-brand text-white shadow-[0_0_0_3px_var(--page),0_0_0_4px_var(--line)]"
    :class="large ? 'size-16' : 'size-10'"
    role="img"
    aria-label="Ava"
  >
    <AvaKite :class="large ? 'w-11' : 'w-7'" />
  </span>
</template>
