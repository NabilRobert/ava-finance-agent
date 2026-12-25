<script setup lang="ts">
// Yosan's answer as the Ask page shows it: paragraphs, lists, and figures as a table
// (AnswerTable: Entry · Date · Amount, scrolling sideways when it is wider than the card).
// The blocks come from lib/answer.ts; words settle in one by one as they stream, as before.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { answerBlocks, type Inline } from '@/lib/answer'
import { isPhoneScreen } from '@/lib/screen'
import AnswerTable from './AnswerTable.vue'

const props = defineProps<{ answer: string; isDone: boolean }>()
const { t, locale } = useI18n()
// A phone's table is narrow: its days are written "05/12/26" (lib/month.ts: numericDate).
const isPhone = isPhoneScreen()

const blocks = computed(() =>
  answerBlocks(
    props.answer,
    [t('ask.table.entry'), t('ask.table.date'), t('ask.table.amount')],
    locale.value,
    props.isDone,
    isPhone,
  ),
)

// A part's words and the spaces between them, so each word can settle in. Each is an
// inline-block that keeps its spaces (pre-wrap) and, when one word is wider than the card
// (a name with no spaces, a link), breaks anywhere rather than running off the card.
function words(part: Inline): string[] {
  return part.text.split(/(\s+)/).filter(Boolean)
}

function partClass(part: Inline): Record<string, boolean> {
  return {
    'font-semibold text-ink': part.isBold,
    italic: part.isItalic,
    'rounded-xl bg-line/40 px-1 font-mono text-[0.9em]': part.isCode,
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
            class="inline-block max-w-full whitespace-pre-wrap wraps-anywhere animate-word"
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
      <AnswerTable v-else-if="block.kind === 'table'" :table="block" :label="$t('ask.answerTable')" />
      <pre v-else class="m-0 overflow-x-auto rounded-xl bg-line/30 p-2.5 text-sm">{{ block.text }}</pre>
    </template>
  </div>
</template>
