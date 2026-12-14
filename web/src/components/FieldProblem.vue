<script setup lang="ts">
// What's wrong with one field, under it (board AsetAddError): a small alert line in the
// danger colour, read out when it appears (role=alert).
import { CircleAlert } from 'lucide-vue-next'

defineProps<{ text: string }>()
</script>

<template>
  <span class="flex items-center gap-1.5 text-[12.5px] leading-[1.4] font-semibold text-neg" role="alert">
    <CircleAlert class="size-3.5 shrink-0" aria-hidden="true" />{{ text }}
  </span>
</template>
