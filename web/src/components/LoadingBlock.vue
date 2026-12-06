<script setup lang="ts">
// Placeholders where content will appear: the month card, a donut with its legend and
// chart bars breathe; list rows are sketched in pencil scribbles, as the design does.
// Hidden from screen readers, which hear the page's own "loading" text instead.
import ScribbleLines from './ScribbleLines.vue'

const BAR_HEIGHTS = ['40%', '65%', '50%', '80%', '55%', '70%', '45%', '60%', '75%', '50%', '65%', '85%']
const STAGGER_S = 0.1

withDefaults(defineProps<{ kind: 'card' | 'donut' | 'bars' | 'rows'; rows?: number }>(), { rows: 5 })
</script>

<template>
  <div aria-hidden="true">
    <div v-if="kind === 'card'" class="flex flex-col gap-3.5 rounded-xs bg-brand px-[22px] py-5 md:px-8 md:py-7">
      <span class="loading-bar h-2.5 w-[45%] bg-white/22" />
      <span class="loading-bar h-[30px] w-4/5 bg-white/30 md:h-12" />
      <span class="flex gap-4">
        <span class="loading-bar h-2.5 w-[30%] bg-white/22" />
        <span class="loading-bar h-2.5 w-[30%] bg-white/22" />
      </span>
    </div>
    <div v-else-if="kind === 'donut'" class="flex items-center gap-4">
      <span class="size-[150px] shrink-0 rounded-full border-[22px] border-line animate-breathe" />
      <span class="flex flex-1 flex-col gap-2.5">
        <span class="loading-bar bg-line h-2.5 w-4/5" />
        <span class="loading-bar bg-line h-2.5 w-3/5" />
        <span class="loading-bar bg-line h-2.5 w-[70%]" />
      </span>
    </div>
    <div v-else-if="kind === 'bars'" class="flex h-[120px] items-end gap-1.5">
      <span
        v-for="(height, index) in BAR_HEIGHTS"
        :key="index"
        class="loading-bar bg-line flex-1"
        :style="{ height, animationDelay: `${index * STAGGER_S}s` }"
      />
    </div>
    <ul v-else class="m-0 list-none p-0">
      <li
        v-for="row in rows"
        :key="row"
        class="grid h-[50px] grid-cols-[28px_minmax(0,1fr)_64px] items-center gap-3.5 border-b border-line"
      >
        <span class="size-7 rounded-full border border-dashed border-muted/60" />
        <ScribbleLines :widths="[0.45 + (row % 3) * 0.15]" />
        <ScribbleLines :widths="[0.9]" />
      </li>
    </ul>
  </div>
</template>
