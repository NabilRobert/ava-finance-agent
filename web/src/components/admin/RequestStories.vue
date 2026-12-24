<script setup lang="ts">
// Requests as stories (boards Activity, DesktopActivity): Proses Yosan's latest, and the Logs
// page's history grouped by day (D101). On a phone a story opens in its card; on a desktop
// the picked story shows in a panel beside the list, the first one to begin with. A new
// first request (another filter, a reload) opens the first story again, while older pages
// added below keep the open one. Slots: #above sits over the list in its column, #title
// heads the list, #empty replaces an empty list and #after follows it.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ActivityRequest, FixTarget } from '@/lib/activity'
import { buildStories, type Story } from '@/lib/activityStories'
import { dayHeading, withDayHeadings } from '@/lib/dates'
import { localIsoDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import RequestPanel from './RequestPanel.vue'
import RequestRow from './RequestRow.vue'

const props = defineProps<{
  requests: ActivityRequest[]
  tracesUrl: string | null
  isRefreshing: boolean
  byDay?: boolean // a heading before each day's first story, on this device's clock
}>()
const emit = defineEmits<{ fix: [target: FixTarget] }>()
const { locale } = useI18n()

const stories = computed(() => buildStories(props.requests))
const CLOSED = 'closed' // every card closed on a phone
const openId = ref('') // the story open: its request id, '' for the first, or CLOSED
const openStory = computed(() =>
  openId.value === '' ? stories.value[0] : stories.value.find((story) => story.request.request_id === openId.value),
)
// The desktop's panel always shows a story: the open one, else the first.
const panelStory = computed(() => openStory.value ?? stories.value[0])

// A history reaches past this year, so older days carry their year.
const thisYear = computed(() => localIsoDate().slice(0, 4))
function dayOf(story: Story): string {
  return localIsoDate(new Date(story.request.started_at))
}
function headingOf(day: string): string {
  return dayHeading(locale.value as Lang, day, !day.startsWith(thisYear.value))
}
const rows = computed(() =>
  props.byDay ? withDayHeadings(stories.value, dayOf, headingOf) : stories.value.map((item) => ({ item, heading: '' })),
)

watch(
  () => props.requests[0]?.request_id,
  () => {
    openId.value = ''
  },
)

function toggle(requestId: string): void {
  openId.value = openStory.value?.request.request_id === requestId ? CLOSED : requestId
}
</script>

<template>
  <div
    class="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] xl:gap-7"
    :class="isRefreshing ? 'refreshing' : ''"
  >
    <div class="flex min-w-0 flex-col gap-6">
      <slot name="above" />
      <section class="flex flex-col gap-2.5 md:gap-3">
        <slot name="title" />
        <slot v-if="!requests.length" name="empty" />
        <ul
          v-else
          class="m-0 flex list-none flex-col gap-2.5 p-0 md:card md:gap-0 md:overflow-hidden md:rounded-[22px]"
        >
          <template v-for="row in rows" :key="row.item.request.request_id">
            <li
              v-if="row.heading"
              class="mt-1.5 text-xs font-semibold text-muted first:mt-0 md:mt-0 md:border-t md:border-line md:bg-sunk md:px-5 md:py-2 md:first:border-t-0"
              data-test="day-heading"
            >
              {{ row.heading }}
            </li>
            <RequestRow
              :request="row.item.request"
              :save="row.item.save"
              :traces-url="tracesUrl"
              :is-open="row.item === openStory"
              @toggle="toggle(row.item.request.request_id)"
              @fix="emit('fix', $event)"
            />
          </template>
        </ul>
        <slot name="after" />
      </section>
    </div>
    <RequestPanel
      v-if="panelStory"
      class="max-md:hidden"
      :request="panelStory.request"
      :save="panelStory.save"
      :traces-url="tracesUrl"
      @fix="emit('fix', $event)"
    />
  </div>
</template>
