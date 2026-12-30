<script setup lang="ts">
// The plan reminder's pop-up (D138, D160): one of the reminders a plan's end brings, or the
// good news that a plan began, as a dialog (a bottom sheet on a phone). It leads to the Paket
// page; close to the freeze or the deletion it offers the person's data too. Closing it, either
// way, tells Ava it was seen (lib/ownPlan.ts); taking the data leaves it open, as paying may
// still follow.
import { CalendarClock } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import type { PlanReminder, ReminderKind } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import OverlayPanel from '../ui/OverlayPanel.vue'
import DownloadData from './DownloadData.vue'

const OFFERS_DOWNLOAD: readonly ReminderKind[] = ['last_extra_day', 'before_deletion']

const props = defineProps<{ reminder: PlanReminder }>()
const emit = defineEmits<{ close: [] }>()
const { t, locale } = useI18n()
const words = (part: string): string => t(`plan.reminder.${props.reminder.kind}.${part}`, dates.value)

// Ava offers a reminder for days after it was owed (reminder_reads.py: SHOWN_ON_THE_WEB_FOR),
// so the words name the day rather than "today" (bug 182).
const dates = computed(() => {
  const lang = locale.value as Lang
  const { ends_on, frozen_on, deleted_on } = props.reminder
  return {
    date: dayWithYear(ends_on, lang),
    frozen: dayWithYear(frozen_on, lang),
    deleted: deleted_on ? dayWithYear(deleted_on, lang) : '',
  }
})
const title = computed(() => words('title'))
</script>

<template>
  <OverlayPanel kind="dialog" :label="title" @close="emit('close')">
    <div
      class="flex flex-col gap-5 px-6 pt-3 pb-[calc(2.125rem+env(safe-area-inset-bottom))] md:p-8"
      data-test="plan-reminder"
    >
      <span class="h-[5px] w-10 self-center rounded-sm bg-line md:hidden" aria-hidden="true" />
      <header class="flex items-center gap-3.5">
        <span class="grid size-12 shrink-0 place-items-center rounded-full bg-brand text-gold">
          <CalendarClock class="size-[22px]" aria-hidden="true" />
        </span>
        <h2 class="m-0 text-2xl" data-test="plan-reminder-title">{{ title }}</h2>
      </header>
      <p class="m-0 text-[15px] leading-[1.5]" data-test="plan-reminder-note">{{ words('note') }}</p>
      <div class="flex flex-col gap-2.5">
        <RouterLink
          to="/plan"
          class="btn btn-primary w-full no-underline"
          data-test="plan-reminder-open"
          @click="emit('close')"
        >
          {{ words('open') }}
        </RouterLink>
        <DownloadData v-if="OFFERS_DOWNLOAD.includes(reminder.kind)" class="w-full" />
        <button type="button" class="btn btn-quiet w-full" data-test="plan-reminder-close" @click="emit('close')">
          {{ words('close') }}
        </button>
      </div>
    </div>
  </OverlayPanel>
</template>
