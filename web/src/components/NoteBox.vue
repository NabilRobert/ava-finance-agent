<script setup lang="ts">
// A quiet note on the sunk colour with an icon for its kind (component sheet: NoteBox): not
// an entry (a question bubble), a card number left out (a lock), anything Yosan couldn't
// do (an alert), or how something works for now (info: Businesses' admin-only note).
import { CircleAlert, Info, Lock, MessageCircleQuestion } from 'lucide-vue-next'

export type NoteKind = 'question' | 'lock' | 'alert' | 'info'
const ICONS = { question: MessageCircleQuestion, lock: Lock, alert: CircleAlert, info: Info }

defineProps<{ kind: NoteKind; text: string }>()
</script>

<template>
  <p class="m-0 flex gap-3 rounded-2xl bg-sunk px-4 py-3.5 text-sm leading-[1.45]" role="status">
    <component :is="ICONS[kind]" class="mt-px size-[18px] shrink-0 text-muted" aria-hidden="true" />
    <span>{{ text }}</span>
  </p>
</template>
