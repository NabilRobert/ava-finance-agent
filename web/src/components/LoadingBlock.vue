<script setup lang="ts">
// Grey placeholders, breathing, where content will appear: the month card, a donut with
// its legend, chart bars, or list rows. Hidden from screen readers, which hear the
// page's own "loading" text instead.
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
      <span
        class="size-[150px] shrink-0 rounded-full border-[22px] border-line motion-safe:animate-[pulse-dot_1.4s_ease-in-out_infinite]"
      />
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
        class="grid grid-cols-[28px_minmax(0,1fr)_auto] items-center gap-3.5 border-b border-line py-[15px]"
      >
        <span class="loading-bar bg-line size-7 rounded-full" />
        <span class="flex flex-col gap-2">
          <span class="loading-bar bg-line h-2.5 w-3/5" />
          <span class="loading-bar bg-line h-2 w-1/3" />
        </span>
        <span class="loading-bar bg-line h-2.5 w-16" />
      </li>
    </ul>
  </div>
</template>
