<script setup lang="ts">
// How an announcement will look to a reader of one language (D142): as the bell's item (the bell's own
// BellAnnouncement), and for a big or maintenance one as its chat message. The words
// are the ones that reader gets by the fallback rule (lib/announcements.ts: textFor), so
// a blank Japanese shows the English text here too.
import { computed } from 'vue'
import { isToldInChats, textFor, type Announcement } from '@/lib/announcements'
import type { Lang } from '@/lib/preferences'
import BellAnnouncement from '@/components/bell/BellAnnouncement.vue'

const props = defineProps<{ announcement: Announcement; lang: Lang }>()

const text = computed(() => textFor(props.announcement.texts, props.lang))
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-col gap-1.5">
      <span class="kicker">{{ $t('announcements.preview.bell') }}</span>
      <BellAnnouncement
        :kind="announcement.kind"
        :texts="announcement.texts"
        :ends-at="announcement.ends_at"
        :lang="lang"
        :is-unread="false"
        data-test="look-bell"
      />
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
