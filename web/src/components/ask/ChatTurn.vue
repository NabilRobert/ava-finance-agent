<script setup lang="ts">
// One message and Ava's reply. The message is the person's bubble (a stamp, with any
// receipts sent). The reply is one of: Ava reading (typing dots), an answer (AnswerBody:
// its words settle in one by one, figures as a table) with its sources tab at the end, a refusal, a draft to save
// ("Aku catat ini?") and what became of it, a quiet note, or what went wrong on the alert
// card (board AskError) with "Coba lagi" for a question left unanswered. A "Topik baru"
// marker is a line across the thread instead (D37).
import { CircleAlert, FileText, RotateCw } from 'lucide-vue-next'
import { computed, defineAsyncComponent } from 'vue'
import { useI18n } from 'vue-i18n'
import { citedEntryIds } from '@/lib/citations'
import { fullDate } from '@/lib/dates'
import type { ChatTurn } from '@/lib/chat'
import type { Rating } from '@/lib/chatThread'
import { receiptUrl } from '@/lib/receipts'
import type { SavedEntry } from '@/lib/types'
import DraftCard from '@/components/add/DraftCard.vue'
import NoteBox from '@/components/ui/NoteBox.vue'
import AnswerRating from './AnswerRating.vue'
import AnswerSources from './AnswerSources.vue'
import AvaMark from './AvaMark.vue'

// Loaded when first shown (the answer's reader brings markdown-it (about 100 kB): loaded with the first answer), so the page itself loads less.
const AnswerBody = defineAsyncComponent(() => import('./AnswerBody.vue'))

const DOT_DELAYS = ['0s', '0.2s', '0.4s']

// waiting: Ava is on it but nothing has come back yet.
const props = defineProps<{ turn: ChatTurn; waiting?: boolean; businessId: string | null }>()
defineEmits<{ saved: [entry: SavedEntry]; discarded: []; rate: [rating: Rating]; retry: [] }>()
const sources = computed(() => citedEntryIds(props.turn.answer))
const { t, te, locale } = useI18n()
// Yosan's refusal reason (src/ava/metadata/vocabulary.py) in words; one without words stays as sent.
// A plan's refusal says the day the questions come back (D129).
const refusalLine = computed(() => {
  const key = `ask.refusals.${props.turn.refusal}`
  const day = props.turn.backOn ? fullDate(locale.value, props.turn.backOn) : ''
  return te(key) ? t(key, { day }) : props.turn.refusal
})
const hasReply = computed(() =>
  Boolean(
    props.turn.answer ||
    props.turn.kindLine ||
    props.turn.refusal ||
    props.turn.problem ||
    props.turn.note ||
    props.turn.draft ||
    props.turn.savedName ||
    props.turn.isDiscarded,
  ),
)
</script>

<template>
  <div v-if="turn.kind === 'topic'" class="flex items-center gap-3 py-1 text-[13px] text-muted" role="separator">
    <span class="h-px flex-1 bg-line" />{{ $t('ask.topicStarted') }}<span class="h-px flex-1 bg-line" />
  </div>
  <div v-else class="flex flex-col gap-3">
    <div class="flex max-w-[88%] flex-col items-end gap-1 self-end">
      <!-- max-w-full and wraps-anywhere: a word longer than the bubble (a name with no
           spaces) breaks inside it instead of pushing the bubble off the screen. -->
      <div
        class="flex max-w-full flex-col gap-2 rounded-[20px_20px_6px_20px] bg-brand px-2 py-1 text-on-brand shadow-[0_3px_0_var(--color-ledge-brand)] wraps-anywhere animate-drop"
      >
        <span
          v-for="file in turn.files"
          :key="file.name"
          class="flex items-center gap-2.5 rounded-xl bg-on-brand/12 py-1.5 pr-2 pl-1.5 text-sm"
        >
          <FileText class="size-5" aria-hidden="true" />{{ file.name }}
        </span>
        <a
          v-for="receipt in turn.files.length ? [] : turn.receipts"
          :key="receipt.attachment_id"
          :href="receiptUrl(receipt, businessId)"
          target="_blank"
          rel="noopener"
          class="flex items-center gap-2.5 rounded-xl bg-on-brand/12 py-1.5 pr-2 pl-1.5 text-sm text-on-brand"
        >
          <FileText class="size-5" aria-hidden="true" />{{ $t('ask.receipt') }}
        </a>
        <p class="m-0 px-2 py-2 text-[15px] leading-snug">{{ turn.text }}</p>
      </div>
      <span class="text-xs text-muted"
        >{{ turn.askedAt
        }}<template v-if="turn.channel !== 'web'"> · {{ $t(`ask.via.${turn.channel}`) }}</template></span
      >
    </div>

    <div v-if="waiting && !hasReply" class="flex items-start gap-3.5" role="status">
      <AvaMark />
      <span class="flex flex-col gap-1">
        <span class="text-[13px] text-muted italic" lang="en">Yosan</span>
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
      </span>
    </div>

    <div v-if="hasReply" class="flex max-w-[90%] items-start gap-3.5">
      <AvaMark />
      <div class="flex min-w-0 flex-1 flex-col gap-1.5">
        <span class="text-sm text-muted"
          ><b class="font-semibold text-ink" lang="en">Yosan</b> · {{ turn.askedAt }}</span
        >
        <!-- The kind line comes first, above the entry's draft (D156). -->
        <div v-if="turn.kindLine" class="card overflow-hidden rounded-[6px_20px_20px_20px]" data-test="kind-line">
          <AnswerBody :answer="turn.kindLine" :is-done="true" />
        </div>
        <div v-if="turn.answer" class="card overflow-hidden rounded-[6px_20px_20px_20px]" data-test="answer">
          <AnswerBody :answer="turn.answer" :is-done="turn.isDone" />
          <AnswerSources
            v-if="turn.isDone && sources.length"
            :ids="sources"
            :count="turn.entryCount"
            :business-id="businessId"
          />
        </div>
        <AnswerRating
          v-if="turn.answer && turn.isDone && turn.requestId && !turn.isKindText"
          :rating="turn.rating"
          :problem="turn.ratingProblem"
          @rate="$emit('rate', $event)"
        />
        <p v-if="turn.refusal" class="m-0 text-[17px] leading-normal">
          <i class="text-muted">{{ $t('common.refusedLabel') }}</i> {{ refusalLine }}
        </p>
        <template v-if="turn.draft">
          <p class="m-0 rounded-xl border border-line bg-card px-[18px] py-2.5 text-[17px]">
            {{ $t('ask.record') }} <template v-if="turn.files.length">{{ $t('ask.receiptKept') }}</template>
          </p>
          <!-- Ask's draft carries the theme's pattern, like the Catatan tables (pattern.css). -->
          <DraftCard
            :key="turn.draft.draft_id"
            class="bg-pattern-card"
            :draft="turn.draft"
            :business-id="businessId"
            :raw="turn.text"
            @saved="$emit('saved', $event)"
            @closed="$emit('discarded')"
          />
        </template>
        <!-- The saved name is the person's own words: a long one without spaces breaks in the column. -->
        <p v-if="turn.savedName" class="m-0 text-[17px] wraps-anywhere text-pos" role="status">
          ✓ {{ $t('ask.recorded', { name: turn.savedName }) }}
        </p>
        <p v-if="turn.isDiscarded" class="m-0 text-[17px] text-muted">{{ $t('ask.discarded') }}</p>
        <NoteBox v-if="turn.note" :kind="turn.note.kind" :text="turn.note.text" />
        <div
          v-if="turn.problem"
          class="yb-in card flex flex-col gap-3 rounded-[20px] border-[1.5px] border-l-[6px] border-(--cat-red-ink) px-4 py-3.5"
          role="alert"
          data-test="turn-problem"
        >
          <p class="m-0 flex items-start gap-2.5 text-[15px] leading-[1.45]">
            <span class="yb-sway mt-px grid shrink-0 text-(--cat-red-ink)"
              ><CircleAlert class="size-5" aria-hidden="true"
            /></span>
            {{ turn.problem }}
          </p>
          <button
            v-if="!turn.answer && !turn.savedName"
            type="button"
            class="yb-breathe btn btn-sm btn-primary h-10 w-fit shadow-[0_3px_0_var(--color-ledge-brand)]"
            data-test="turn-retry"
            @click="$emit('retry')"
          >
            <RotateCw class="size-4" aria-hidden="true" />{{ $t('common.retry') }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
