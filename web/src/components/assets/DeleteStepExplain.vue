<script setup lang="ts">
// Step 1 of deleting holdings (board AsetDelete1, D57): in the person's own numbers, what
// goes, what stays, when, and that it can't come back after that; with "Unduh salinan
// dulu", the export (holdings included) to keep a copy first.
import { CalendarClock, CircleCheck, Download, Lock, Trash2 } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DeletionFacts } from '@/lib/assets'
import { monthLabel } from '@/lib/dates'
import { BACKUP_DAYS, EXPORT_URL } from '@/lib/holdingDeletion'
import { dayWithYear } from '@/lib/month'

const props = defineProps<{ facts: DeletionFacts }>()
const emit = defineEmits<{ next: []; cancel: [] }>()
const { t, locale } = useI18n()
const points = computed(() => {
  const { count, since, would_delete_on: deleteOn } = props.facts
  const goes = since
    ? t('assets.delete.goesNote', { n: count, month: monthLabel(locale.value, since.slice(0, 7)) })
    : t('assets.delete.goesNoteEmpty')
  return [
    { icon: Trash2, tone: 'text-neg', title: t('assets.delete.goes'), note: goes },
    { icon: CircleCheck, tone: 'text-pos', title: t('assets.delete.stays'), note: t('assets.delete.staysNote') },
    {
      icon: CalendarClock,
      tone: 'text-brand-ink',
      title: t('assets.delete.when'),
      note: t('assets.delete.whenNote', { date: dayWithYear(deleteOn, locale.value) }),
    },
    {
      icon: Lock,
      tone: 'text-muted',
      title: t('assets.delete.after'),
      note: t('assets.delete.afterNote', { days: BACKUP_DAYS }),
    },
  ]
})
</script>

<template>
  <ol class="m-0 flex list-none flex-col gap-3 rounded-[18px] bg-sunk px-4 py-3.5" data-test="delete-explain">
    <li v-for="point in points" :key="point.title" class="flex items-start gap-3">
      <component :is="point.icon" class="mt-0.5 size-[18px] shrink-0" :class="point.tone" aria-hidden="true" />
      <span class="flex flex-col">
        <span class="text-sm font-bold">{{ point.title }}</span>
        <span class="text-[13px] leading-[1.4] text-muted">{{ point.note }}</span>
      </span>
    </li>
  </ol>
  <div class="flex flex-col gap-2.5">
    <a :href="EXPORT_URL" download class="btn btn-quiet no-underline" data-test="download-copy">
      <Download class="size-[18px]" aria-hidden="true" />{{ $t('assets.delete.download') }}
    </a>
    <button type="button" class="btn btn-primary" data-test="delete-next" @click="emit('next')">
      {{ $t('assets.delete.next') }}
    </button>
    <button type="button" class="btn btn-quiet" @click="emit('cancel')">{{ $t('common.cancel') }}</button>
  </div>
</template>
