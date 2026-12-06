<script setup lang="ts">
// Pencil scribbles sketching where lines of text will go while they load (the design's
// "Memuat"): wavy strokes drawn in one after another, then fading, on a loop.
const WIDTH = 260
const STAGGER_S = 0.25

// widths: how long each line is, as a share of the full width (0..1).
const props = withDefaults(defineProps<{ widths?: number[]; gap?: number }>(), {
  widths: () => [1, 0.8, 0.45],
  gap: 30,
})

function wave(share: number, y: number): string {
  const end = Math.max(44, Math.round(WIDTH * share))
  let path = `M4 ${y} Q 24 ${y - 8} 44 ${y}`
  for (let x = 84; x <= end; x += 40) path += ` T ${x} ${y}`
  return path
}
const height = 18 + (props.widths.length - 1) * props.gap
</script>

<template>
  <svg
    :viewBox="`0 0 ${WIDTH} ${height}`"
    class="h-auto w-full max-w-[260px]"
    fill="none"
    stroke="var(--line)"
    stroke-width="3"
    stroke-linecap="round"
    aria-hidden="true"
  >
    <path
      v-for="(share, index) in widths"
      :key="index"
      :d="wave(share, 9 + index * gap)"
      :stroke-dasharray="WIDTH"
      class="motion-safe:animate-[scribble_2.6s_ease-in-out_infinite_both]"
      :style="{ animationDelay: `${index * STAGGER_S}s` }"
    />
  </svg>
</template>
