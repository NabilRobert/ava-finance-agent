<script setup lang="ts">
// Numbered steps (component sheet: StepList): each number in the display face, gold on a
// brand circle; how Yosan works, how to start. quiet is sign-in's plainer list (board SignIn):
// the number on a sunk circle, one line each. roomy is a card's own list (board
// DesktopBusinesses, "Cara kerja usaha"): larger numbers, more room between the steps.
// plain is a walkthrough's "do this" lines (boards SheetWalk1–4): the brand numbers, the
// words not bold, with room for the line to wrap. A line that is more than plain words fills
// `title-1`, `title-2`, … in place of its title (Google's button names in bold), and a
// control under it (the Google Sheet's address, code or link field) fills `step-1`, ….
defineProps<{ steps: { title: string; note?: string }[]; quiet?: boolean; roomy?: boolean; plain?: boolean }>()
</script>

<template>
  <ol class="m-0 flex list-none flex-col p-0" :class="quiet ? 'gap-2.5' : roomy ? 'gap-[18px]' : 'gap-3.5'">
    <li
      v-for="(step, index) in steps"
      :key="step.title"
      class="grid gap-3"
      :class="[
        quiet ? 'items-center' : roomy ? 'items-start' : 'items-baseline',
        roomy ? 'grid-cols-[36px_minmax(0,1fr)] gap-3.5' : 'grid-cols-[30px_minmax(0,1fr)]',
      ]"
    >
      <span
        class="grid place-items-center rounded-full"
        :class="
          quiet
            ? 'size-[26px] bg-sunk text-[13px] font-bold text-brand-ink'
            : roomy
              ? 'font-display size-9 bg-brand text-base text-gold'
              : 'font-display size-7 bg-brand text-sm text-gold'
        "
        >{{ index + 1 }}</span
      >
      <span class="flex flex-col gap-0.5" :class="roomy ? 'gap-[3px]' : ''">
        <span
          :class="[
            quiet || plain ? '' : 'font-bold',
            roomy ? 'text-base' : 'text-[15px]',
            plain ? 'leading-normal' : '',
          ]"
          ><slot :name="`title-${index + 1}`">{{ step.title }}</slot></span
        >
        <span v-if="step.note" class="leading-snug text-muted" :class="roomy ? 'text-sm' : 'text-[13px]'">{{
          step.note
        }}</span>
        <span v-if="$slots[`step-${index + 1}`]" class="mt-2.5 block"><slot :name="`step-${index + 1}`" /></span>
      </span>
    </li>
  </ol>
</template>
