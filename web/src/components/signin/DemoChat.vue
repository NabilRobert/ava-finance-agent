<script setup lang="ts">
// The sign-in page's little demo: a note, Ava's draft, a question and its answer,
// written in one after another. Decoration only, so screen readers skip it.
const STAGGER_MS = 700

const lines = [
  { key: 'note', isAva: false },
  { key: 'noted', isAva: true },
  { key: 'ask', isAva: false },
  { key: 'answer', isAva: true },
]
</script>

<template>
  <div class="flex flex-col gap-2.5" aria-hidden="true">
    <span
      v-for="(line, index) in lines"
      :key="line.key"
      class="max-w-[85%] rounded-xs px-3.5 py-2 text-[17px] leading-snug opacity-0 motion-safe:animate-[chat-in_420ms_var(--ease-pen)_forwards] motion-reduce:opacity-100"
      :class="line.isAva ? 'self-start bg-white/12 text-white' : 'self-end bg-white text-ink'"
      :style="{ animationDelay: `${index * STAGGER_MS}ms` }"
    >
      {{ $t(`signin.demo.${line.key}`) }}
    </span>
  </div>
</template>
