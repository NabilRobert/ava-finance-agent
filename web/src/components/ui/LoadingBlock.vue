<script setup lang="ts">
// Placeholders where content will appear, as the design's "Loading states" board draws
// them: the month card and chart bars breathe; the donut is its own ring, at the real
// donut's size, with a turning arc; list rows and the Ask thread are sketched in pencil
// scribbles. Hidden from screen readers, which hear the page's own "loading" text instead.
import ScribbleLines from '../brand/ScribbleLines.vue'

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
    <div
      v-if="kind === 'card'"
      class="flex flex-col gap-3 rounded-[20px] bg-brand p-[18px] md:rounded-3xl md:px-6 md:py-[22px]"
    >
      <span class="loading-bar h-2.5 w-[45%] rounded-[5px] bg-on-brand/22" />
      <span class="loading-bar h-[30px] w-4/5 rounded-lg bg-on-brand/30 md:h-10" />
      <span class="flex gap-3">
        <span class="loading-bar h-2.5 w-[30%] rounded-[5px] bg-on-brand/22" />
        <span class="loading-bar h-2.5 w-[30%] rounded-[5px] bg-gold/35" />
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
        class="loading-bar flex-1 rounded-t-md rounded-b-none bg-line"
        :style="{ height, animationDelay: `${index * STAGGER_S}s` }"
      />
    </div>
    <div v-else-if="kind === 'chat'" class="flex flex-col gap-5 pt-1" data-test="chat-placeholder">
      <template v-for="exchange in CHAT_EXCHANGES" :key="exchange">
        <span class="w-3/5 self-end rounded-xl border border-line bg-card px-4 py-3 md:w-2/5">
          <ScribbleLines :widths="[0.5 + exchange * 0.2]" />
        </span>
        <span class="w-4/5"><ScribbleLines :widths="[1, 0.85, 0.4]" /></span>
      </template>
    </div>
    <ul v-else class="m-0 list-none p-0">
      <li
        v-for="row in rows"
        :key="row"
        class="grid h-16 grid-cols-[44px_minmax(0,1fr)_64px] items-center gap-3 border-b border-line last:border-b-0"
      >
        <span class="size-11 rounded-full bg-line" />
        <ScribbleLines :widths="[0.45 + (row % 3) * 0.15]" />
        <ScribbleLines :widths="[0.9]" />
      </li>
    </ul>
  </div>
</template>
