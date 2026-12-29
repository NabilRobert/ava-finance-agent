<script setup lang="ts">
// The Logs page (D101), for the admin only: every request Yosan handled, at any age, newest
// first and grouped by day, as Catatan lists entries. Proses Yosan, which opens it, looks back
// a day or a week; this goes back to the first request. A page of 50 loads at a time, and
// reaching the foot (or its button) loads the next, older page, which starts where the last
// one ended, so requests that arrive meanwhile don't shift it. The filters are Proses
// Yosan's, with a span of days, open at either end, in place of its window. Metadata only,
// except requests that may show in full, as there (src/ava/activity/details.py).
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  loadHistory,
  type ActivityHistory,
  type ActivityRequest,
  type Channel,
  type FixTarget,
  type HistoryFilter,
  type RunCursor,
} from '@/lib/activity'
import { loadApprovedPeople } from '@/lib/approvals'
import type { DayRange } from '@/lib/dateRange'
import { dayHeading } from '@/lib/dates'
import { failureMessage } from '@/lib/failure'
import { localIsoDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { useRunChoices } from '@/lib/runChoices'
import type { ApprovedPerson } from '@/lib/types'
import { whenSeen } from '@/lib/whenSeen'
import ActivityFilters from '@/components/admin/ActivityFilters.vue'
import ActivityFixPanel from '@/components/admin/ActivityFixPanel.vue'
import ActivityPhoneHeader from '@/components/admin/ActivityPhoneHeader.vue'
import RequestStories from '@/components/admin/RequestStories.vue'
import DayRangeFields from '@/components/entries/DayRangeFields.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'

const { t, locale } = useI18n()
const { kinds, channels, categories } = useRunChoices()
const span = ref<DayRange>({ from: '', to: '' }) // '' leaves that end open
const kind = ref('')
const channel = ref<Channel | ''>('') // one channel, or '' for every channel
const onlyProblems = ref(false)
const onlyAi = ref(false) // only questions a model wrote or tried to write (D150)
const person = ref('') // one person's user id, or '' for everyone
const category = ref('')
const lookedUp = ref('') // a request id looked up, or '' for the list
const isLookupOpen = ref(false)

const requests = ref<ActivityRequest[]>([])
const nextCursor = ref<RunCursor | null>(null) // null: nothing older matches
const tracesUrl = ref<string | null>(null)
const hasLoaded = ref(false)
const isLoading = ref(true) // the newest page, after a filter changed
const isLoadingOlder = ref(false)
const problem = ref('') // the newest page failed: the list gives way to the error
const olderProblem = ref('') // an older page failed: the list stays, the foot says why
const fixing = ref<FixTarget | null>(null)
const everyone = ref<ApprovedPerson[]>([])
// Each new filter starts a new list: an older page asked for before it is dropped.
let listNumber = 0
// A category reads 200 runs a page and may match none of them (D101): a page with no rows
// but a cursor isn't the end, so the next is read at once, up to this many, before the foot
// asks the admin to go on.
const MAX_EMPTY_PAGES = 10

const people = computed(() => [
  { value: '', label: t('activity.everyone') },
  ...everyone.value.map((row) => ({ value: row.user_id, label: row.display_name ?? row.who })),
])
// How far back the list has read so far: where the next page starts, which a category's
// empty pages move past too.
const shownBackTo = computed(() => {
  const cursor = nextCursor.value
  return cursor ? dayHeading(locale.value as Lang, localIsoDate(new Date(cursor.started_at)), true) : ''
})

function filter(before?: RunCursor): HistoryFilter {
  return {
    kind: kind.value,
    channel: channel.value,
    onlyProblems: onlyProblems.value,
    onlyAi: onlyAi.value,
    userId: person.value || undefined,
    requestId: lookedUp.value || undefined,
    category: category.value || undefined,
    fromDay: span.value.from,
    toDay: span.value.to,
    before,
  }
}

// A page with rows, or the last of MAX_EMPTY_PAGES empty ones, or the end. The filter is
// read once, so a change meanwhile can't mix two filters in one list.
async function pageWithRows(before?: RunCursor): Promise<ActivityHistory> {
  const asked = filter(before)
  let page = await loadHistory(asked)
  let pagesRead = 1
  while (!page.requests.length && page.next_cursor && pagesRead < MAX_EMPTY_PAGES) {
    page = await loadHistory({ ...asked, before: page.next_cursor })
    pagesRead += 1
  }
  return page
}

async function load(): Promise<void> {
  const number = ++listNumber
  isLoading.value = true
  try {
    const page = await pageWithRows()
    if (number !== listNumber) return
    requests.value = page.requests
    nextCursor.value = page.next_cursor
    tracesUrl.value = page.traces_url
    problem.value = ''
    olderProblem.value = ''
    hasLoaded.value = true
  } catch (error) {
    if (number === listNumber) problem.value = failureMessage(error)
  } finally {
    if (number === listNumber) isLoading.value = false
  }
}

async function loadOlder(): Promise<void> {
  const before = nextCursor.value
  if (!before || isLoading.value || isLoadingOlder.value) return
  const number = listNumber
  isLoadingOlder.value = true
  try {
    const page = await pageWithRows(before)
    if (number !== listNumber) return
    requests.value = [...requests.value, ...page.requests]
    nextCursor.value = page.next_cursor
    olderProblem.value = ''
  } catch (error) {
    if (number === listNumber) olderProblem.value = failureMessage(error)
  } finally {
    isLoadingOlder.value = false
  }
}

async function afterFix(): Promise<void> {
  fixing.value = null
  await load()
}

whenSeen(useTemplateRef<HTMLElement>('foot'), () => void loadOlder())
onMounted(() => {
  void load()
  // Picking a person is a nicety: without the list, everyone stays shown.
  void loadApprovedPeople()
    .then((list) => (everyone.value = list.people))
    .catch(() => undefined)
})
watch([span, kind, channel, onlyProblems, onlyAi, person, category, lookedUp], load)
</script>

<template>
  <div class="flex flex-col gap-4 md:gap-6">
    <ActivityPhoneHeader
      v-model:lookup-open="isLookupOpen"
      :title="$t('nav.logs')"
      :note="$t('activity.logs.phoneNote')"
      back-to="activity"
      :back-label="$t('activity.logs.back')"
    />
    <p class="m-0 -mt-2 max-w-[720px] text-[15px] leading-normal text-muted max-md:hidden">
      {{ $t('activity.logs.note') }}
    </p>
    <ActivityFilters
      v-model:kind="kind"
      v-model:channel="channel"
      v-model:person="person"
      v-model:category="category"
      v-model:only-problems="onlyProblems"
      v-model:only-ai="onlyAi"
      v-model:looked-up="lookedUp"
      :kinds="kinds"
      :channels="channels"
      :people="people"
      :categories="categories"
      :is-loading="isLoading"
      :is-lookup-open="isLookupOpen"
      @refresh="load"
    >
      <template #span>
        <DayRangeFields v-model="span" class="basis-full max-md:min-w-0 md:max-w-[340px] md:basis-auto" is-open-ended />
      </template>
    </ActivityFilters>
    <ErrorState v-if="problem" :title="$t('activity.logs.loadFailed')" :note="problem" @retry="load" />
    <LoadingBlock v-else-if="isLoading && !hasLoaded" kind="rows" />
    <RequestStories
      v-else
      :requests="requests"
      :traces-url="tracesUrl"
      :is-refreshing="isLoading"
      by-day
      @fix="fixing = $event"
    >
      <template #empty>
        <EmptyState
          v-if="!nextCursor"
          :title="onlyProblems ? $t('activity.logs.emptyProblems') : $t('activity.logs.empty')"
        />
      </template>
      <template #after>
        <!-- Keyed by the rows loaded: a foot still in view after rows arrive is watched anew,
             so it loads on; one that loaded nothing waits for the button. -->
        <div
          v-if="requests.length || nextCursor"
          :key="requests.length"
          ref="foot"
          class="flex flex-col items-center gap-2 py-2 text-[13px] text-muted"
        >
          <template v-if="nextCursor">
            <span v-if="olderProblem" class="text-ink" role="alert">{{ olderProblem }}</span>
            <span data-test="shown-back-to">{{ $t('activity.logs.shownBackTo', { day: shownBackTo }) }}</span>
            <button
              type="button"
              class="btn btn-sm btn-quiet h-11"
              :disabled="isLoadingOlder"
              :aria-busy="isLoadingOlder"
              data-test="load-older"
              @click="loadOlder"
            >
              {{ $t('activity.logs.loadOlder') }}
            </button>
          </template>
          <span v-else data-test="logs-end">{{ $t('activity.logs.end') }}</span>
        </div>
      </template>
    </RequestStories>
    <ActivityFixPanel v-if="fixing" :target="fixing" @close="fixing = null" @saved="afterFix" />
  </div>
</template>
