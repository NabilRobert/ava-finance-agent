<script setup lang="ts">
// A section's heading in the display face with an optional link on its right (component
// sheet: SectionHead): "Terbaru · Lihat semua".
defineProps<{ title: string }>()
</script>

<template>
  <div class="flex items-baseline justify-between gap-3">
    <h2 class="m-0 text-[22px] leading-tight">{{ title }}</h2>
    <span class="text-sm font-semibold whitespace-nowrap text-muted"><slot /></span>
  </div>
</template>
