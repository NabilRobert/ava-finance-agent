<script setup lang="ts">
// Ava's round mark beside its answers: an italic "A" on the brand colour, until Ava has
// an original logo.
defineProps<{ large?: boolean }>()
</script>

<template>
  <span
    class="grid shrink-0 place-items-center rounded-full bg-brand font-semibold text-white italic shadow-[0_0_0_3px_var(--page),0_0_0_4px_var(--line)]"
    :class="large ? 'size-16 text-3xl' : 'size-10 text-xl'"
    aria-label="Ava"
    >A</span
  >
</template>
