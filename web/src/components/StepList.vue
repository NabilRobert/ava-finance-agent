<script setup lang="ts">
// Numbered steps (component sheet: StepList): each number in the display face, gold on a
// brand circle; how Yosan works, how to start, how to sign in by bot.
defineProps<{ steps: { title: string; note?: string }[] }>()
</script>

<template>
  <ol class="m-0 flex list-none flex-col gap-3.5 p-0">
    <li
      v-for="(step, index) in steps"
      :key="step.title"
      class="grid grid-cols-[30px_minmax(0,1fr)] items-baseline gap-3"
    >
      <span class="font-display grid size-7 place-items-center rounded-full bg-brand text-sm text-gold">{{
        index + 1
      }}</span>
      <span class="flex flex-col gap-0.5">
        <span class="text-[15px] font-bold">{{ step.title }}</span>
        <span v-if="step.note" class="text-[13px] leading-snug text-muted">{{ step.note }}</span>
      </span>
    </li>
  </ol>
</template>
