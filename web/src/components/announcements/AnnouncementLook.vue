<script setup lang="ts">
// How an announcement will look to a reader of one language (D142): as the bell's item, drawn
// like BellPanel's notices, and for a big or maintenance one as its chat message. The words
// are the ones that reader gets by the fallback rule (lib/announcements.ts: textFor), so
// a blank Japanese shows the English text here too.
import { Megaphone } from 'lucide-vue-next'
import { computed } from 'vue'
import { isToldInChats, textFor, type Announcement } from '@/lib/announcements'
import { dayAndTime } from '@/lib/month'
import type { Lang } from '@/lib/preferences'

const props = defineProps<{ announcement: Announcement; lang: Lang }>()

const text = computed(() => textFor(props.announcement.texts, props.lang))
const endsAt = computed(() => (props.announcement.ends_at ? dayAndTime(props.announcement.ends_at, props.lang) : ''))
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-col gap-1.5">
      <span class="kicker">{{ $t('announcements.preview.bell') }}</span>
      <div class="flex gap-3 rounded-[20px] bg-sunk p-3.5 text-ink" data-test="look-bell">
        <span class="grid size-9 shrink-0 place-items-center rounded-full bg-brand text-gold">
          <Megaphone class="size-[18px]" aria-hidden="true" />
        </span>
        <span class="flex min-w-0 flex-1 flex-col gap-[3px]">
          <span class="text-[15px] font-bold break-words">{{ text.title }}</span>
          <span class="text-sm leading-[1.45] break-words whitespace-pre-line text-muted">{{ text.body }}</span>
          <span v-if="endsAt" class="text-[13px] text-muted">{{
            $t('announcements.preview.until', { date: endsAt })
          }}</span>
        </span>
      </div>
    </div>
    <div v-if="isToldInChats(announcement.kind)" class="flex flex-col gap-1.5">
      <span class="kicker">{{ $t('announcements.preview.chat') }}</span>
      <div
        class="max-w-[420px] rounded-2xl rounded-tl-sm border border-line bg-card px-4 py-3 text-sm leading-[1.45]"
        data-test="look-chat"
      >
        <p class="m-0 font-bold break-words">{{ text.title }}</p>
        <p class="m-0 mt-1.5 break-words whitespace-pre-line">{{ text.body }}</p>
      </div>
    </div>
  </div>
</template>
