<script setup lang="ts">
// A button's label that turns into a spinner and "Menyimpan…" while its call runs.
// The button's own icon goes in the slot and gives way to the spinner.
import { LoaderCircle } from 'lucide-vue-next'

defineProps<{ busy: boolean; label: string; busyLabel: string }>()
</script>

<template>
  <LoaderCircle v-if="busy" class="size-4 animate-spin" aria-hidden="true" />
  <slot v-else />
  <span :role="busy ? 'status' : undefined">{{ busy ? busyLabel : label }}</span>
</template>
