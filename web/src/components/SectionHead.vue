<script setup lang="ts">
// A section's heading with an optional link or note on its right: "Terbaru · Lihat semua".
defineProps<{ title: string }>()
</script>

<template>
  <div class="flex items-baseline justify-between gap-3">
    <h2 class="m-0 text-[22px] font-semibold md:text-2xl">{{ title }}</h2>
    <span class="text-[15px] whitespace-nowrap text-muted"><slot /></span>
  </div>
</template>
