<script setup lang="ts">
// A quiet note on the sunk colour with an icon for its kind (component sheet: NoteBox): not
// an entry (a question bubble), a card number left out (a lock), anything Yosan couldn't
// do (an alert), how something works for now (info: Businesses' admin-only note), or
// something Yosan keeps waiting on (a clock: Google not answering, board SheetPaused), or
// a tip about the browser (a monitor: the sign-in link's "open in your own browser").
// `warn` is the gold warning of something the person can fix (board SheetLost), read out
// at once.
import { CircleAlert, Clock, Info, Lock, MessageCircleQuestion, Monitor } from 'lucide-vue-next'

export type NoteKind = 'question' | 'lock' | 'alert' | 'info' | 'clock' | 'monitor'
const ICONS = {
  question: MessageCircleQuestion,
  lock: Lock,
  alert: CircleAlert,
  info: Info,
  clock: Clock,
  monitor: Monitor,
}

defineProps<{ kind: NoteKind; text: string; warn?: boolean }>()
</script>

<template>
  <p
    class="m-0 flex gap-3 rounded-2xl px-4 py-3.5 text-sm leading-[1.45]"
    :class="warn ? 'bg-(--cat-gold-tint)' : 'bg-sunk'"
    :role="warn ? 'alert' : 'status'"
  >
    <component
      :is="ICONS[kind]"
      class="mt-px size-[18px] shrink-0"
      :class="warn ? 'text-(--cat-gold-ink)' : 'text-muted'"
      aria-hidden="true"
    />
    <span>{{ text }}</span>
  </p>
</template>
