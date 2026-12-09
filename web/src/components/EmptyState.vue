<script setup lang="ts">
// A page with nothing in it yet (boards EntriesEmpty, WawasanEmpty, AskEmpty, AdminEmpty,
// ActivityEmpty, BusinessesEmpty): Yosan's badge, a heading in the display face, a note, and
// an action in the `action` slot (a breathing button: the `dc-breathe` class).
import YosanMascot from './YosanMascot.vue'

defineProps<{ title: string }>()
</script>

<template>
  <section class="card flex flex-col items-start gap-3.5 px-[22px] pt-[22px] pb-6" data-test="empty-state">
    <YosanMascot />
    <div class="flex flex-col gap-1.5">
      <h2 class="m-0 text-[21px] leading-tight">{{ title }}</h2>
      <span class="text-[15px] leading-normal text-muted"><slot /></span>
    </div>
    <slot name="action" />
  </section>
</template>
