<script setup lang="ts">
// One row of Account's settings card (boards Account, DesktopAccount): the setting's name
// and its note on the left, its control on the right. On a phone a note shows under the
// row, and only where the board keeps it (`phoneNote`); on a desktop it sits under the name.
// The `below` slot holds anything that opens under the row (the summary's preview).
// On a phone the control drops under the name, at the right, when the two can't share a line
// (larger text, a wide control); the name keeps at least 5.5rem, about two words, before
// that. With `wraps`, the name's own content decides instead: a long email takes the line.
defineProps<{ label: string; note?: string; phoneNote?: boolean; wraps?: boolean }>()
</script>

<template>
  <div class="flex flex-col gap-1.5 border-b border-line py-3 last:border-b-0 md:py-4">
    <div class="flex items-center justify-between gap-2.5 max-md:flex-wrap max-md:justify-end md:gap-4">
      <span
        class="flex min-w-[min(5.5rem,100%)] flex-1 flex-col gap-0.5 md:min-w-0"
        :class="{ 'max-md:basis-auto': wraps }"
      >
        <span class="text-[15px] font-semibold md:text-base">{{ label }}</span>
        <span v-if="note" class="text-[13px] leading-[1.45] text-muted max-md:hidden">{{ note }}</span>
        <slot name="aside" />
      </span>
      <slot />
    </div>
    <span v-if="note && phoneNote" class="text-[12.5px] leading-[1.45] text-muted md:hidden">{{ note }}</span>
    <slot name="below" />
  </div>
</template>
