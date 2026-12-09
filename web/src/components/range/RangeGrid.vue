<script setup lang="ts">
// Squares to pick a span from by dragging across them, or by tapping the first and then
// the last (also across blocks, and across pages: the first tap waits). It knows nothing
// about dates: each cell says which days it covers, and the range picked runs from the
// first cell's first day to the last cell's last day. RangeCalendar gives it days, months
// or years.
import { computed, ref } from 'vue'
import { ordered, type DayRange, type RangeCell } from '@/lib/dateRange'

export interface CellBlock {
  title?: string
  cells: RangeCell[]
  header?: string[] // a row above the cells, e.g. the weekdays
}

defineProps<{ blocks: CellBlock[]; columns: number; label: string }>()
const range = defineModel<DayRange | null>({ required: true })
const anchor = defineModel<RangeCell | null>('anchor', { default: null }) // the first tap, kept across pages
const hovered = ref<RangeCell | null>(null)
const isDragging = ref(false)

// While a span is being picked, the squares between its start and the pointer light up.
const shown = computed<DayRange | null>(() => {
  if (anchor.value && hovered.value) return spanOf(anchor.value, hovered.value)
  return range.value
})

function spanOf(first: RangeCell, second: RangeCell): DayRange {
  const starts = ordered(first.from, second.from)
  const ends = ordered(first.to, second.to)
  return { from: starts.from, to: ends.to }
}

function isInside(cell: RangeCell): boolean {
  return shown.value !== null && cell.from >= shown.value.from && cell.to <= shown.value.to
}

function isEdge(cell: RangeCell): boolean {
  return shown.value !== null && (cell.from === shown.value.from || cell.to === shown.value.to)
}

// One look per square, so two backgrounds never fight: the span's ends, inside it, or out.
function cellClass(cell: RangeCell): string {
  // A neighbouring month's day only fills the week; its own month shows it beside.
  if (cell.isMuted) return 'invisible pointer-events-none'
  if (isEdge(cell)) return 'rounded-xl bg-brand-ink font-semibold text-page'
  if (isInside(cell)) return 'bg-sunk'
  return 'hover:bg-sunk/60'
}

function finish(cell: RangeCell): void {
  if (!anchor.value) return
  range.value = spanOf(anchor.value, cell)
  anchor.value = null
  hovered.value = null
}

function press(cell: RangeCell, event: PointerEvent): void {
  // Let the pointer move over other squares: touch would otherwise stay on the first one.
  ;(event.target as HTMLElement).releasePointerCapture?.(event.pointerId)
  if (anchor.value) return finish(cell) // the second tap
  anchor.value = cell
  hovered.value = cell
  isDragging.value = true
}

function release(cell: RangeCell): void {
  if (!isDragging.value) return
  isDragging.value = false
  if (anchor.value && cell.key !== anchor.value.key) finish(cell) // a drag ended elsewhere
}

function choose(cell: RangeCell): void {
  if (!anchor.value) {
    anchor.value = cell
    hovered.value = cell
    return
  }
  finish(cell)
}
</script>

<template>
  <div class="flex flex-wrap gap-5 select-none" role="group" :aria-label="label" @pointerleave="isDragging = false">
    <div v-for="(block, index) in blocks" :key="block.title ?? index" class="flex min-w-60 flex-1 flex-col gap-2">
      <span v-if="block.title" class="text-center text-[15px] font-semibold">{{ block.title }}</span>
      <div class="grid gap-y-1" :style="{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }">
        <span v-for="(name, column) in block.header ?? []" :key="column" class="text-center text-xs text-muted">
          {{ name }}
        </span>
        <button
          v-for="cell in block.cells"
          :key="cell.key"
          type="button"
          class="h-10 touch-none text-[15px] transition-colors duration-(--dur-ui)"
          :class="cellClass(cell)"
          :aria-pressed="isInside(cell)"
          :data-key="cell.key"
          @pointerdown="press(cell, $event)"
          @pointerenter="hovered = anchor ? cell : hovered"
          @pointerup="release(cell)"
          @keydown.enter.prevent="choose(cell)"
          @keydown.space.prevent="choose(cell)"
        >
          {{ cell.label }}
        </button>
      </div>
    </div>
  </div>
</template>
