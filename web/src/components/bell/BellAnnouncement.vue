<script setup lang="ts">
// One of the admin's announcements as the bell shows it (D142), drawn like BellPanel's
// notices: its icon, the title and words in the reader's language by the fallback rule
// (lib/announcements.ts: textFor), when a maintenance one ends, and a dot while unread. The
// Pengumuman page's preview draws the same item, so the admin sees what people will.
import { Megaphone, Wrench } from 'lucide-vue-next'
import { computed } from 'vue'
import { textFor, type AnnouncementKind, type AnnouncementTexts } from '@/lib/announcements'
import { dayAndTime } from '@/lib/month'
import type { Lang } from '@/lib/preferences'

const props = defineProps<{
  kind: AnnouncementKind
  texts: AnnouncementTexts
  endsAt: string | null // maintenance only
  lang: Lang
  isUnread: boolean
}>()

const text = computed(() => textFor(props.texts, props.lang))
const until = computed(() => (props.endsAt ? dayAndTime(props.endsAt, props.lang) : ''))
const icon = computed(() => (props.kind === 'maintenance' ? Wrench : Megaphone))
</script>

<template>
  <div class="flex gap-3 rounded-[20px] bg-sunk p-3.5 text-ink" data-test="bell-announcement">
    <span class="grid size-9 shrink-0 place-items-center rounded-full bg-brand text-gold">
      <component :is="icon" class="size-[18px]" aria-hidden="true" />
    </span>
    <span class="flex min-w-0 flex-1 flex-col gap-[3px]">
      <span class="text-[15px] font-bold break-words">{{ text.title }}</span>
      <span class="text-sm leading-[1.45] break-words whitespace-pre-line text-muted">{{ text.body }}</span>
      <span v-if="until" class="text-[13px] text-muted">{{ $t('bell.until', { date: until }) }}</span>
    </span>
    <span v-if="isUnread" class="mt-1.5 size-2.5 shrink-0 rounded-full bg-brand-ink" data-test="bell-unread">
      <span class="sr-only">{{ $t('bell.unread') }}</span>
    </span>
  </div>
</template>
