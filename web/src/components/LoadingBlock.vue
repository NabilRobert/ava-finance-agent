<script setup lang="ts">
// Placeholders where content will appear, as the design's "Loading states" board draws
// them: the month card and chart bars breathe; the donut is its own ring, at the real
// donut's size, with a turning arc; list rows and the Ask thread are sketched in pencil
// scribbles. Hidden from screen readers, which hear the page's own "loading" text instead.
import ScribbleLines from './ScribbleLines.vue'

const BAR_HEIGHTS = ['40%', '65%', '50%', '80%', '55%', '70%', '45%', '60%', '75%', '50%', '65%', '85%']
const STAGGER_S = 0.1
// CategoryDonut's ring: a circumference of 100 in a 42-wide box, 7 wide.
const RING_RADIUS = 15.915
const RING_WIDTH = 7
// The donut's width: the phone's compact circle, then the wide screen's md or lg one.
const DONUT_SIZE = { md: 'size-[128px] md:size-[150px]', lg: 'size-[128px] md:size-[200px]' } as const
const CHAT_EXCHANGES = 2

withDefaults(defineProps<{ kind: 'card' | 'donut' | 'bars' | 'rows' | 'chat'; rows?: number; size?: 'md' | 'lg' }>(), {
  rows: 5,
  size: 'md',
})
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
    <div v-else-if="kind === 'donut'" class="flex items-center gap-4" data-test="donut-placeholder">
      <svg viewBox="0 0 42 42" class="shrink-0" :class="DONUT_SIZE[size]">
        <circle cx="21" cy="21" :r="RING_RADIUS" fill="none" stroke="var(--sunk)" :stroke-width="RING_WIDTH" />
        <circle
          cx="21"
          cy="21"
          :r="RING_RADIUS"
          fill="none"
          stroke="var(--chart)"
          :stroke-width="RING_WIDTH"
          stroke-dasharray="18 82"
          stroke-linecap="round"
          class="origin-center motion-safe:animate-spin"
        />
      </svg>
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
    <div v-else-if="kind === 'chat'" class="flex flex-col gap-5 pt-1" data-test="chat-placeholder">
      <template v-for="exchange in CHAT_EXCHANGES" :key="exchange">
        <span class="w-3/5 self-end rounded-xs border border-line bg-card px-4 py-3 md:w-2/5">
          <ScribbleLines :widths="[0.5 + exchange * 0.2]" />
        </span>
        <span class="w-4/5"><ScribbleLines :widths="[1, 0.85, 0.4]" /></span>
      </template>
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
