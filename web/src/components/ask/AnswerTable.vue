<script setup lang="ts">
// One table in Yosan's answer (Entry · Date · Amount, or a table Yosan wrote). A table wider
// than the answer card scrolls sideways inside it, edge to edge, with a fade on the right
// while there is more (lib/sideScroll). A name keeps a readable width and wraps past its
// limit; dates and amounts stay on one line. On a phone (under `sm`) the text is a size
// smaller and a name may wrap narrower, so Entry · Date · Amount fits a 390px screen: at full
// size it needed 332px of the card's 271, and the amounts were cut off under the fade.
import type { AnswerBlock } from '@/lib/answer'
import { useSideScroll } from '@/lib/sideScroll'

defineProps<{ table: Extract<AnswerBlock, { kind: 'table' }>; label: string }>()
const { hasMoreRight, measure } = useSideScroll()

// The card's side padding moves onto the outer cells, so rows run under the card's edge.
const EDGE_CELLS = 'first:pl-[18px] last:pr-[18px]'

function cellClass(isAmount: boolean, column: number): string {
  if (isAmount) return 'text-right whitespace-nowrap tabular-nums'
  return column > 0 ? 'whitespace-nowrap' : 'min-w-20 max-w-64 wraps-anywhere sm:min-w-36'
}
</script>

<template>
  <div class="relative -mx-[18px] animate-drop">
    <div
      ref="scroller"
      class="overflow-x-auto [scrollbar-width:thin]"
      role="region"
      :aria-label="label"
      tabindex="0"
      data-test="answer-table-scroller"
      @scroll="measure"
    >
      <table class="w-full border-collapse max-sm:text-[15px]" data-test="answer-table">
        <thead v-if="table.header">
          <tr class="border-b border-line text-left text-sm text-muted">
            <th
              v-for="(cell, column) in table.header"
              :key="column"
              class="py-1 pr-3 font-normal whitespace-nowrap"
              :class="[EDGE_CELLS, { 'text-right': table.isAmount[column] }]"
            >
              {{ cell }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, rowIndex) in table.rows" :key="rowIndex" class="border-b border-line/60 last:border-0">
            <td
              v-for="(cell, column) in row"
              :key="column"
              class="py-1.5 pr-3 align-top"
              :class="[EDGE_CELLS, cellClass(table.isAmount[column] ?? false, column)]"
            >
              {{ cell }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <span
      v-if="hasMoreRight"
      class="pointer-events-none absolute inset-y-0 right-0 w-8 bg-linear-to-r from-transparent to-card"
      aria-hidden="true"
      data-test="answer-table-fade"
    />
  </div>
</template>
