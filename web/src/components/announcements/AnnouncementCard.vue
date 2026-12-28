<script setup lang="ts">
// One announcement in the admin's Pengumuman (D142): its kind and state, the Indonesian title,
// its dates, and once a big or maintenance one has gone out, how many chat messages were sent.
// A draft offers Ubah, Pratinjau and Hapus; a live one Turunkan. Hapus and Turunkan each ask
// first, and Turunkan says plainly what it can't undo: messages already sent stay sent.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { isToldInChats, type Announcement, type AnnouncementKind, type AnnouncementState } from '@/lib/announcements'
import { dayAndTime } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import ConfirmBox from '../ui/ConfirmBox.vue'

// What is out now is teal; what is over is quiet; what was pulled is red.
const STATE_COLOURS: Record<AnnouncementState, string> = {
  draft: 'bg-sunk text-muted',
  live: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)',
  ended: 'bg-sunk text-muted',
  taken_down: 'bg-(--cat-red-tint) text-(--cat-red-ink)',
}
// The kinds that reach the chats stand out more than the bell-only one.
const KIND_COLOURS: Record<AnnouncementKind, string> = {
  small: 'bg-sunk text-ink',
  big: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)',
  maintenance: 'bg-(--cat-pink-tint) text-(--cat-pink-ink)',
}

const props = defineProps<{ announcement: Announcement; busy: boolean }>()
const emit = defineEmits<{ edit: []; preview: []; delete: []; 'take-down': [] }>()
const { t, locale } = useI18n()
const confirming = ref<'delete' | 'take-down' | null>(null)

const when = (iso: string): string => dayAndTime(iso, locale.value as Lang)

const dates = computed<string[]>(() => {
  const { created_at, published_at, ends_at, taken_down_at } = props.announcement
  const lines = [
    published_at
      ? t('announcements.dates.published', { date: when(published_at) })
      : t('announcements.dates.created', { date: when(created_at) }),
  ]
  if (ends_at) lines.push(t('announcements.dates.endsAt', { date: when(ends_at) }))
  if (taken_down_at) lines.push(t('announcements.dates.takenDown', { date: when(taken_down_at) }))
  return lines
})
const isToldShown = computed(() => isToldInChats(props.announcement.kind) && props.announcement.state !== 'draft')
// A small one never reached a chat, so taking it down only clears the bell.
const isChatAnnouncement = computed(() => isToldInChats(props.announcement.kind))

function confirm(): void {
  const chosen = confirming.value
  confirming.value = null
  if (chosen === 'delete') emit('delete')
  if (chosen === 'take-down') emit('take-down')
}
</script>

<template>
  <article class="card flex flex-col gap-3 p-4" :data-test="`announcement-${announcement.state}`">
    <header class="flex flex-wrap items-center gap-2">
      <span class="chip h-auto py-1 text-[13px]" :class="KIND_COLOURS[announcement.kind]">{{
        $t(`announcements.kinds.${announcement.kind}`)
      }}</span>
      <span class="chip h-auto py-1 text-[13px]" :class="STATE_COLOURS[announcement.state]" data-test="state">{{
        $t(`announcements.states.${announcement.state}`)
      }}</span>
    </header>
    <h3 class="m-0 text-[17px] font-bold break-words">{{ announcement.texts.id.title }}</h3>
    <ul class="m-0 flex list-none flex-col gap-1 p-0 text-sm text-muted">
      <li v-for="line in dates" :key="line">{{ line }}</li>
      <template v-if="isToldShown">
        <li data-test="told-telegram">{{ $t('announcements.told.telegram', announcement.told.telegram) }}</li>
        <li data-test="told-whatsapp">{{ $t('announcements.told.whatsapp', announcement.told.whatsapp) }}</li>
      </template>
    </ul>
    <ConfirmBox
      v-if="confirming === 'delete'"
      :message="$t('announcements.confirm.delete')"
      :confirm-label="$t('announcements.confirm.deleteYes')"
      :busy="busy"
      @confirm="confirm"
      @cancel="confirming = null"
    />
    <ConfirmBox
      v-else-if="confirming === 'take-down'"
      :message="$t('announcements.confirm.takeDown')"
      :confirm-label="$t('announcements.confirm.takeDownYes')"
      :busy="busy"
      @confirm="confirm"
      @cancel="confirming = null"
    >
      <p class="m-0 text-sm">{{ $t('announcements.confirm.leavesBell') }}</p>
      <template v-if="isChatAnnouncement">
        <p class="m-0 text-sm">{{ $t('announcements.confirm.dropsUnsent') }}</p>
        <p class="m-0 text-sm font-semibold" data-test="sent-stays">{{ $t('announcements.confirm.sentStays') }}</p>
      </template>
    </ConfirmBox>
    <div v-else-if="announcement.state === 'draft'" class="button-row flex-wrap">
      <button
        type="button"
        class="btn btn-sm btn-primary"
        :disabled="busy"
        data-test="preview"
        @click="emit('preview')"
      >
        {{ $t('announcements.actions.preview') }}
      </button>
      <button type="button" class="btn btn-sm btn-quiet" :disabled="busy" data-test="edit" @click="emit('edit')">
        {{ $t('announcements.actions.edit') }}
      </button>
      <button
        type="button"
        class="btn btn-sm btn-quiet"
        :disabled="busy"
        data-test="delete"
        @click="confirming = 'delete'"
      >
        {{ $t('announcements.actions.delete') }}
      </button>
    </div>
    <div v-else-if="announcement.state === 'live'" class="button-row">
      <button
        type="button"
        class="btn btn-sm btn-quiet"
        :disabled="busy"
        data-test="take-down"
        @click="confirming = 'take-down'"
      >
        {{ $t('announcements.actions.takeDown') }}
      </button>
    </div>
  </article>
</template>
