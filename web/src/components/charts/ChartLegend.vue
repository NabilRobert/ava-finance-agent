<script setup lang="ts">
// A chart's key (board ComponentsData: "dengan legenda"): a 10px swatch per series, a box for
// bars, a dash or dots for a line, with its name. Each is a button: tapping it hides that
// series on the chart (the swatch shrinks, the name fades and is struck through) and tapping
// again brings it back; the chart animates the change (chart-motion.css). Items: lib/legend.ts.
import type { LegendItem } from '@/lib/legend'

defineProps<{ items: LegendItem[] }>()
const emit = defineEmits<{ toggle: [key: string] }>()
</script>

<template>
  <ul class="m-0 flex list-none flex-wrap items-center gap-x-1 gap-y-0.5 p-0" data-test="chart-legend">
    <li v-for="item in items" :key="item.key">
      <button
        type="button"
        class="lg-item flex h-7 items-center gap-1.5 rounded-xl px-2 text-xs text-muted hover:bg-sunk md:text-[13px]"
        :aria-pressed="!item.isHidden"
        :data-test="`legend-${item.key}`"
        @click="emit('toggle', item.key)"
      >
        <span
          v-if="item.mark === 'box'"
          class="lg-swatch size-2.5 shrink-0 rounded-[3px]"
          :style="{ background: item.color }"
          aria-hidden="true"
        />
        <span
          v-else
          class="lg-swatch w-[18px] shrink-0 border-t-[3px]"
          :class="item.mark === 'dash' ? 'border-dashed' : 'border-dotted'"
          :style="{ borderColor: item.color }"
          aria-hidden="true"
        />
        <span class="lg-name">{{ item.label }}</span>
      </button>
    </li>
  </ul>
</template>
