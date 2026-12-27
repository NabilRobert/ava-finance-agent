<script setup lang="ts">
// 👍 and 👎 under one of Yosan's answers (A7). It shows the thumb kept and says why when the
// last one wasn't; the page keeps it (lib/chat.ts: rate), so a reload shows it.
import { ThumbsDown, ThumbsUp } from 'lucide-vue-next'
import type { Rating, RatingProblem } from '@/lib/chatThread'

defineProps<{ rating: Rating | null; problem: RatingProblem | null }>()
defineEmits<{ rate: [rating: Rating] }>()

const THUMBS = [
  { rating: 'up', icon: ThumbsUp, label: 'ask.rateUp' },
  { rating: 'down', icon: ThumbsDown, label: 'ask.rateDown' },
] as const
const PROBLEM_TEXT: Record<RatingProblem, string> = { unsaved: 'ask.rateFailed', gone: 'ask.rateGone' }
</script>

<template>
  <div class="flex items-center gap-1 px-1" data-test="answer-rating">
    <button
      v-for="thumb in THUMBS"
      :key="thumb.rating"
      class="flex size-8 items-center justify-center rounded-xl transition-colors duration-(--dur-ui)"
      :class="rating === thumb.rating ? 'bg-plum/15 text-plum-ink' : 'text-muted hover:bg-sunk hover:text-ink'"
      :aria-label="$t(thumb.label)"
      :aria-pressed="rating === thumb.rating"
      :data-test="`rate-${thumb.rating}`"
      @click="$emit('rate', thumb.rating)"
    >
      <component :is="thumb.icon" class="size-4" aria-hidden="true" />
    </button>
    <span v-if="problem" class="text-[13px] text-neg" role="alert">{{ $t(PROBLEM_TEXT[problem]) }}</span>
    <span v-else-if="rating" class="text-[13px] text-muted" role="status">{{ $t('ask.rated') }}</span>
  </div>
</template>
