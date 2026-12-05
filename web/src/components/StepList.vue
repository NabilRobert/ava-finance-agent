<script setup lang="ts">
// Numbered steps in italic circles: how Ava works, how to start, how to sign in by bot.
defineProps<{ steps: { title: string; note?: string }[]; small?: boolean }>()
</script>

<template>
  <ol class="m-0 flex list-none flex-col gap-3 p-0">
    <li
      v-for="(step, index) in steps"
      :key="step.title"
      class="grid grid-cols-[28px_minmax(0,1fr)] items-baseline gap-3"
    >
      <span class="grid size-[26px] place-items-center rounded-full border border-ink text-sm italic">{{
        index + 1
      }}</span>
      <span class="flex flex-col gap-0.5">
        <span :class="small ? 'text-base' : 'text-lg font-semibold'">{{ step.title }}</span>
        <span v-if="step.note" class="text-[15px] leading-snug text-muted">{{ step.note }}</span>
      </span>
    </li>
  </ol>
</template>
