<script setup lang="ts">
// The card every page section sits in, with an optional title and a link beside it.
defineProps<{ title?: string; linkTo?: string; linkLabel?: string }>()
</script>

<template>
  <section class="rounded-3xl border border-line bg-card p-5 shadow-sm">
    <header v-if="title" class="mb-3 flex items-center justify-between gap-2">
      <h2 class="font-semibold">{{ title }}</h2>
      <RouterLink v-if="linkTo" :to="linkTo" class="text-sm text-plum dark:text-mint">{{ linkLabel }}</RouterLink>
    </header>
    <slot />
  </section>
</template>
