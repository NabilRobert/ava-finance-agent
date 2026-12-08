<script setup lang="ts">
// Yosan's answer as the Ask page shows it: paragraphs, lists, and figures as a table
// (Entry · Date · Amount, amounts on the right, long names wrapping in their cell). The
// blocks come from lib/answer.ts; words settle in one by one as they stream, as before.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { answerBlocks, type Inline } from '@/lib/answer'

const props = defineProps<{ answer: string; isDone: boolean }>()
const { t, locale } = useI18n()
// A phone's table is narrow: its days are written "05/12/26" (lib/month.ts: numericDate).
const DESKTOP = '(min-width: 768px)'
const isPhone = window.matchMedia?.(DESKTOP).matches === false

const blocks = computed(() =>
  answerBlocks(
    props.answer,
    [t('ask.table.entry'), t('ask.table.date'), t('ask.table.amount')],
    locale.value,
    props.isDone,
    isPhone,
  ),
)

// A part's words and the spaces between them, so each word can settle in.
function words(part: Inline): string[] {
  return part.text.split(/(\s+)/).filter(Boolean)
}

// Amounts line up on the right; dates stay on one line; a long name wraps in its cell.
function cellClass(isAmount: boolean, column: number): string {
  if (isAmount) return 'text-right whitespace-nowrap tabular-nums'
  return column > 0 ? 'whitespace-nowrap' : 'break-words'
}

function partClass(part: Inline): Record<string, boolean> {
  return {
    'font-semibold text-ink': part.isBold,
    italic: part.isItalic,
    'rounded-xs bg-line/40 px-1 font-mono text-[0.9em]': part.isCode,
  }
}
</script>

<template>
  <div class="flex flex-col gap-2.5 px-[18px] py-2.5 text-[17px] leading-normal text-pretty md:text-lg">
    <template v-for="(block, index) in blocks" :key="index">
      <p v-if="block.kind === 'paragraph'" class="m-0 whitespace-pre-line" data-test="answer-paragraph">
        <template v-for="(part, partIndex) in block.parts" :key="partIndex">
          <span
            v-for="(word, wordIndex) in words(part)"
            :key="wordIndex"
            class="inline-block whitespace-pre animate-word"
            :class="partClass(part)"
            >{{ word }}</span
          >
        </template>
      </p>
      <ul v-else-if="block.kind === 'list'" class="m-0 flex list-none flex-col gap-1 p-0" data-test="answer-list">
        <li
          v-for="(item, itemIndex) in block.items"
          :key="itemIndex"
          class="flex gap-2"
          :style="{ paddingLeft: `${item.depth * 1.25}rem` }"
        >
          <span class="shrink-0 text-muted" aria-hidden="true">{{ item.marker }}</span>
          <span class="min-w-0 whitespace-pre-line">
            <span v-for="(part, partIndex) in item.parts" :key="partIndex" :class="partClass(part)">{{
              part.text
            }}</span>
          </span>
        </li>
      </ul>
      <table v-else-if="block.kind === 'table'" class="w-full border-collapse animate-drop" data-test="answer-table">
        <thead v-if="block.header">
          <tr class="border-b border-line text-left text-sm text-muted">
            <th
              v-for="(cell, column) in block.header"
              :key="column"
              class="py-1 pr-3 font-normal last:pr-0"
              :class="{ 'text-right': block.isAmount[column] }"
            >
              {{ cell }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, rowIndex) in block.rows" :key="rowIndex" class="border-b border-line/60 last:border-0">
            <td
              v-for="(cell, column) in row"
              :key="column"
              class="py-1.5 pr-3 align-top last:pr-0"
              :class="cellClass(block.isAmount[column] ?? false, column)"
            >
              {{ cell }}
            </td>
          </tr>
        </tbody>
      </table>
      <pre v-else class="m-0 overflow-x-auto rounded-xs bg-line/30 p-2.5 text-sm">{{ block.text }}</pre>
    </template>
  </div>
</template>
