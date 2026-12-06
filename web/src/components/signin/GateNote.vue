<script setup lang="ts">
// What the sign-in page says when there's no way in yet, the design's gate cards: a
// thank-you card while an account waits for approval, or a quiet line with an icon for a
// used link, an account Ava isn't for, or Ava being out of reach.
import { Ban, CloudOff, Hourglass, Link2Off } from 'lucide-vue-next'

type Kind = 'waiting' | 'link' | 'declined' | 'unreachable'
const ICONS = { waiting: Hourglass, link: Link2Off, declined: Ban, unreachable: CloudOff }

defineProps<{ kind: Kind; text: string; title?: string }>()
</script>

<template>
  <section
    v-if="kind === 'waiting'"
    class="flex gap-3.5 rounded-xs bg-card p-6 shadow-[0_6px_20px_rgb(6_24_32/0.08)]"
    role="status"
  >
    <Hourglass class="size-6 shrink-0 text-plum-ink" aria-hidden="true" />
    <span class="flex flex-col gap-1.5">
      <span class="text-xl font-semibold">{{ title }}</span>
      <span class="text-base leading-normal">{{ text }}</span>
    </span>
  </section>
  <p v-else class="m-0 flex gap-3 px-1 text-[15px] leading-snug text-muted" role="alert">
    <component :is="ICONS[kind]" class="mt-0.5 size-[18px] shrink-0" aria-hidden="true" />{{ text }}
  </p>
</template>
