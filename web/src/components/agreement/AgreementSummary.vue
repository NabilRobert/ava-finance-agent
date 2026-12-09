<script setup lang="ts">
// The agreement in six short parts (board Agreement), each with a round icon on a tint:
// what Yosan is and isn't, what not to send, what it keeps, who else handles it, and how
// long. A reading aid only: the full text is a tap away and is what's agreed to.
import { Ban, CircleAlert, Clock, Database, Info, Share2 } from 'lucide-vue-next'

const PARTS = [
  { key: 'about', icon: Info, tone: 'bg-(--cat-blue-tint) text-(--cat-blue-ink)' },
  { key: 'notAdvice', icon: CircleAlert, tone: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)' },
  { key: 'dontSend', icon: Ban, tone: 'bg-(--cat-red-tint) text-neg' },
  { key: 'kept', icon: Database, tone: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)' },
  { key: 'others', icon: Share2, tone: 'bg-(--cat-pink-tint) text-(--cat-pink-ink)' },
  { key: 'howLong', icon: Clock, tone: 'bg-sunk text-muted' },
] as const
</script>

<template>
  <div class="flex flex-col gap-3.5" data-test="agreement-summary">
    <div v-for="part in PARTS" :key="part.key" class="flex gap-3">
      <span class="grid size-[34px] shrink-0 place-items-center rounded-full" :class="part.tone">
        <component :is="part.icon" class="size-[18px]" aria-hidden="true" />
      </span>
      <div class="flex flex-col gap-0.5">
        <h2 class="m-0 font-sans text-[15px] font-bold">{{ $t(`agreement.summary.${part.key}.title`) }}</h2>
        <p class="m-0 text-[13px] leading-[1.45] text-muted">{{ $t(`agreement.summary.${part.key}.note`) }}</p>
      </div>
    </div>
  </div>
</template>
