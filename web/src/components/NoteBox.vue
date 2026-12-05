<script setup lang="ts">
// A quiet note on sunk paper with an icon for its kind: not an entry (a question
// bubble), a card number left out (a lock), or anything Ava couldn't do (an alert).
import { CircleAlert, Lock, MessageCircleQuestion } from 'lucide-vue-next'

export type NoteKind = 'question' | 'lock' | 'alert'
const ICONS = { question: MessageCircleQuestion, lock: Lock, alert: CircleAlert }

defineProps<{ kind: NoteKind; text: string }>()
</script>

<template>
  <p class="m-0 flex gap-3 rounded-xs bg-sunk px-4 py-3.5 text-base leading-snug" role="status">
    <component :is="ICONS[kind]" class="mt-0.5 size-[18px] shrink-0 text-muted" aria-hidden="true" />
    <span>{{ text }}</span>
  </p>
</template>
