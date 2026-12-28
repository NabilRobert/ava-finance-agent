<script setup lang="ts">
// The plan reminder's pop-up (D138): one of the three reminders a plan's end brings (D137), as
// a dialog (a bottom sheet on a phone). Before Gratis it leads to the Paket page to renew;
// once on Gratis it says what Gratis gives, from Ava's catalogue. Closing it, either way,
// tells Ava it was seen (lib/planReminder.ts).
import { CalendarClock } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import type { PlanLimits, PlanReminder } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import OverlayPanel from '../ui/OverlayPanel.vue'

const props = defineProps<{ reminder: PlanReminder; gratisLimits: PlanLimits | null }>()
const emit = defineEmits<{ close: [] }>()
const { t, locale } = useI18n()
const words = (part: string, named: Record<string, string | number> = {}): string =>
  t(`plan.reminder.${props.reminder.kind}.${part}`, named)

// Ava offers a reminder for days after it was owed (reminder_reads.py: SHOWN_ON_THE_WEB_FOR),
// so the words name the day rather than "today" (bug 182).
const dates = computed(() => {
  const lang = locale.value as Lang
  return { date: dayWithYear(props.reminder.ends_on, lang), gratis: dayWithYear(props.reminder.gratis_on, lang) }
})
const title = computed(() => words('title', dates.value))
const note = computed(() => {
  if (props.reminder.kind !== 'on_gratis') return words('note', dates.value)
  const limits = props.gratisLimits
  if (!limits) return words('noteWithoutLimits')
  return words('note', { questions: limits.ai_questions_per_day, receipts: limits.receipts_per_month })
})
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
      <p class="m-0 text-[15px] leading-[1.5]" data-test="plan-reminder-note">{{ note }}</p>
      <div class="flex flex-col gap-2.5">
        <RouterLink
          to="/plan"
          class="btn btn-primary w-full no-underline"
          data-test="plan-reminder-open"
          @click="emit('close')"
        >
          {{ words('open') }}
        </RouterLink>
        <button type="button" class="btn btn-quiet w-full" data-test="plan-reminder-close" @click="emit('close')">
          {{ words('close') }}
        </button>
      </div>
    </div>
  </OverlayPanel>
</template>
