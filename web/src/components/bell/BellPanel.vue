<script setup lang="ts">
// The bell's panel (D142): a bottom sheet on a phone, a card in the middle of a desktop's
// screen (OverlayPanel's dialog, like What's new). The admin's announcements first, newest
// first, then the release, then the person's own notices, each with its icon, its words and when it came, and a dot while
// unread. A notice opens the page it's about; the release opens What's new. Escape, the scrim
// and Tutup close it, and focus goes back to the bell.
import {
  Banknote,
  CalendarClock,
  CalendarX2,
  CircleCheck,
  CircleX,
  Receipt,
  Snowflake,
  Sparkles,
  Undo2,
} from 'lucide-vue-next'
import { computed, type Component } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  NOTICE_PAGES,
  shortWhen,
  wordsValues,
  type BellAnnouncement as Announcement,
  type BellNotice,
  type NoticeKind,
} from '@/lib/bell'
import { fullDate } from '@/lib/dates'
import type { Lang } from '@/lib/preferences'
import type { Release } from '@/lib/whatsNew'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import BellAnnouncement from './BellAnnouncement.vue'

const props = defineProps<{
  notices: BellNotice[]
  announcements: Announcement[]
  release: Release
  isReleaseUnread: boolean
  hasFailed: boolean
}>()
const emit = defineEmits<{ close: []; 'open-release': [] }>()
const { t, locale } = useI18n()
const lang = computed(() => locale.value as Lang)

const ICONS: Record<NoticeKind, Component> = {
  payment_approved: CircleCheck,
  payment_rejected: CircleX,
  payment_undone: Undo2,
  payment_returned: Banknote,
  proof_waiting: Receipt,
  plan_ends_soon: CalendarClock,
  plan_ends_today: CalendarClock,
  plan_extra_day: CalendarClock,
  plan_freezes_tomorrow: Snowflake,
  plan_deletion_soon: CalendarX2,
  plan_started: CircleCheck,
  plan_active_again: CircleCheck,
}
const DATE_LENGTH = 10 // a release id starts with its day: "2026-12-08"
const releaseDate = computed(() => fullDate(lang.value, props.release.id.slice(0, DATE_LENGTH)))
const isEmpty = computed(() => !props.hasFailed && props.notices.length === 0 && props.announcements.length === 0)
</script>

<template>
  <OverlayPanel kind="dialog" :label="t('bell.title')" @close="emit('close')">
    <div
      class="flex max-h-[80dvh] flex-col gap-4 px-6 pt-3 pb-[calc(1.5rem+env(safe-area-inset-bottom))] md:max-h-[70dvh] md:p-8"
      data-test="bell-panel"
    >
      <span class="h-[5px] w-10 shrink-0 self-center rounded-sm bg-line md:hidden" aria-hidden="true" />
      <h2 class="m-0 shrink-0 text-2xl">{{ t('bell.title') }}</h2>
      <!-- Only the list scrolls: the title and Tutup keep their full height (min-h-0 lets it shrink). -->
      <ul class="m-0 flex min-h-0 list-none flex-col gap-2.5 overflow-y-auto p-0">
        <li v-for="item in announcements" :key="item.announcement_id">
          <BellAnnouncement
            :kind="item.kind"
            :texts="item.texts"
            :ends-at="item.ends_at"
            :lang="lang"
            :is-unread="!item.is_read"
          />
        </li>
        <li>
          <button
            type="button"
            class="flex w-full gap-3 rounded-[20px] bg-sunk p-3.5 text-left text-ink"
            data-test="bell-release"
            @click="emit('open-release')"
          >
            <span class="grid size-9 shrink-0 place-items-center rounded-full bg-brand text-gold">
              <Sparkles class="size-[18px]" aria-hidden="true" />
            </span>
            <span class="flex min-w-0 flex-1 flex-col gap-[3px]">
              <span class="text-[15px] font-bold">{{ t('bell.release.title') }}</span>
              <span class="text-sm leading-[1.45] text-muted">{{ t('bell.release.note', { date: releaseDate }) }}</span>
            </span>
            <span v-if="isReleaseUnread" class="mt-1.5 size-2.5 shrink-0 rounded-full bg-brand-ink">
              <span class="sr-only">{{ t('bell.unread') }}</span>
            </span>
          </button>
        </li>
        <li v-for="notice in notices" :key="notice.notice_id">
          <RouterLink
            :to="{ name: NOTICE_PAGES[notice.kind] }"
            class="flex gap-3 rounded-[20px] bg-sunk p-3.5 text-ink no-underline"
            data-test="bell-notice"
            @click="emit('close')"
          >
            <span class="grid size-9 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-plum-ink">
              <component :is="ICONS[notice.kind]" class="size-[18px]" aria-hidden="true" />
            </span>
            <span class="flex min-w-0 flex-1 flex-col gap-[3px]">
              <span class="text-[15px] font-bold">{{
                t(`bell.kinds.${notice.kind}.title`, wordsValues(notice, lang))
              }}</span>
              <span class="text-sm leading-[1.45] text-muted">
                {{ t(`bell.kinds.${notice.kind}.note`, wordsValues(notice, lang)) }}
              </span>
              <span class="text-[13px] text-muted">{{ shortWhen(lang, notice.created_at) }}</span>
            </span>
            <span
              v-if="!notice.is_read"
              class="mt-1.5 size-2.5 shrink-0 rounded-full bg-brand-ink"
              data-test="bell-unread"
            >
              <span class="sr-only">{{ t('bell.unread') }}</span>
            </span>
          </RouterLink>
        </li>
      </ul>
      <p v-if="hasFailed" class="m-0 text-sm text-muted" role="status" data-test="bell-failed">
        {{ t('bell.loadFailed') }}
      </p>
      <p v-else-if="isEmpty" class="m-0 text-sm text-muted" data-test="bell-empty">{{ t('bell.empty') }}</p>
      <button
        type="button"
        class="btn btn-primary min-h-11 w-full shrink-0"
        data-test="bell-close"
        @click="emit('close')"
      >
        {{ t('bell.close') }}
      </button>
    </div>
  </OverlayPanel>
</template>
