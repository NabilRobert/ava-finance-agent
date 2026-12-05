<script setup lang="ts">
// One question and Ava's answer as it streams in, with how many of the person's entries
// it was answered from. Ava answers from their entries only.
import { Lock } from 'lucide-vue-next'
import { computed } from 'vue'
import { citedEntryCount, withoutCitations } from '@/lib/citations'
import AvaMark from './AvaMark.vue'

export interface Turn {
  question: string
  askedAt: string // "09.12"
  answer: string
  problem: string
}

// waiting: the answer is on its way but no word has arrived yet.
const props = defineProps<{ turn: Turn; waiting?: boolean }>()
const DOT_DELAYS = ['0s', '0.2s', '0.4s']
const sources = computed(() => citedEntryCount(props.turn.answer))
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex max-w-[88%] flex-col items-end gap-1 self-end">
      <p class="m-0 rounded-xs bg-brand px-4 py-[11px] text-lg leading-snug text-white">{{ turn.question }}</p>
      <span class="text-[13px] text-muted">{{ turn.askedAt }}</span>
    </div>
    <div v-if="waiting && !turn.answer && !turn.problem" class="flex items-center gap-3.5" role="status">
      <AvaMark />
      <span class="flex items-center gap-2.5 text-base text-muted">
        <span class="flex gap-1" aria-hidden="true">
          <span
            v-for="delay in DOT_DELAYS"
            :key="delay"
            class="size-1.5 rounded-full bg-plum motion-safe:animate-[pulse-dot_1s_infinite]"
            :style="{ animationDelay: delay }"
          />
        </span>
        {{ $t('loading.readingEntries') }}
      </span>
    </div>
    <div v-if="turn.answer || turn.problem" class="flex max-w-[90%] items-start gap-3.5">
      <AvaMark />
      <div class="flex min-w-0 flex-1 flex-col gap-1.5">
        <span class="text-sm text-muted"><b class="font-semibold text-ink">Ava</b> · {{ turn.askedAt }}</span>
        <div v-if="turn.answer" class="overflow-hidden rounded-xs border border-line bg-card" data-test="answer">
          <p class="m-0 px-[18px] py-2.5 text-lg leading-normal whitespace-pre-line">
            {{ withoutCitations(turn.answer) }}
          </p>
          <div
            v-if="sources"
            class="flex h-10 items-center gap-2.5 border-t border-line bg-sunk px-[18px] text-sm text-muted"
          >
            <span class="whitespace-nowrap text-ink">{{ $t('ask.sources', { n: sources }) }}</span>
            <span class="ml-auto flex items-center gap-1.5 whitespace-nowrap"
              ><Lock class="size-3.5" aria-hidden="true" />{{ $t('ask.onlyYours') }}</span
            >
          </div>
        </div>
        <p v-if="turn.problem" class="m-0 text-neg" role="alert">{{ turn.problem }}</p>
      </div>
    </div>
  </div>
</template>
