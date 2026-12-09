<script setup lang="ts">
// Numbered steps (component sheet: StepList): each number in the display face, gold on a
// brand circle; how Yosan works, how to start. quiet is sign-in's plainer list (board SignIn):
// the number on a sunk circle, one line each.
defineProps<{ steps: { title: string; note?: string }[]; quiet?: boolean }>()
</script>

<template>
  <ol class="m-0 flex list-none flex-col p-0" :class="quiet ? 'gap-2.5' : 'gap-3.5'">
    <li
      v-for="(step, index) in steps"
      :key="step.title"
      class="grid grid-cols-[30px_minmax(0,1fr)] gap-3"
      :class="quiet ? 'items-center' : 'items-baseline'"
    >
      <span
        class="grid place-items-center rounded-full"
        :class="
          quiet
            ? 'size-[26px] bg-sunk text-[13px] font-bold text-brand-ink'
            : 'font-display size-7 bg-brand text-sm text-gold'
        "
        >{{ index + 1 }}</span
      >
      <span class="flex flex-col gap-0.5">
        <span class="text-[15px]" :class="quiet ? '' : 'font-bold'">{{ step.title }}</span>
        <span v-if="step.note" class="text-[13px] leading-snug text-muted">{{ step.note }}</span>
      </span>
    </li>
  </ol>
</template>
