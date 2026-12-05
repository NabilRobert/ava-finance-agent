<script setup lang="ts">
// A centred card for everything shown before Ava's pages: loading, signing in, waiting.
</script>

<template>
  <div class="grid min-h-dvh place-items-center p-4">
    <section class="w-full max-w-md space-y-4 rounded-3xl border border-line bg-card p-6 shadow-sm">
      <p class="text-3xl font-semibold tracking-tight text-brand dark:text-mint">Ava</p>
      <div class="text-ink"><slot /></div>
    </section>
  </div>
</template>
