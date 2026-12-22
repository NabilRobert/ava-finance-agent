<script setup lang="ts">
// A page with nothing in it yet (boards EntriesEmpty, WawasanEmpty, AskEmpty, AdminEmpty,
// ActivityEmpty, BusinessesEmpty): Yosan's badge, a heading in the display face, a note, and
// an action in the `action` slot (a breathing button: the `dc-breathe` class). On a desktop
// the card is one row: a larger badge beside the words.
import YosanMascot from '../brand/YosanMascot.vue'

defineProps<{ title: string }>()
</script>

<template>
  <section
    class="card flex flex-col items-start gap-3.5 px-[22px] pt-[22px] pb-6 md:flex-row md:items-center md:gap-8 md:px-10 md:py-9"
    data-test="empty-state"
  >
    <YosanMascot class="md:hidden" />
    <YosanMascot class="max-md:hidden" :size="88" />
    <div class="flex flex-col items-start gap-3.5 md:gap-2">
      <div class="flex flex-col gap-1.5 md:gap-2">
        <h2 class="m-0 text-[21px] leading-tight md:text-[26px]">{{ title }}</h2>
        <span class="text-[15px] leading-normal text-muted md:text-base"><slot /></span>
      </div>
      <div class="md:mt-1.5"><slot name="action" /></div>
    </div>
  </section>
</template>
