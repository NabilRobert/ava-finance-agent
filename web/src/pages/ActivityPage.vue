<script setup lang="ts">
// "Proses Yosan", for the admin only (D33; boards Activity, DesktopActivity and their
// states): what Yosan did over the last day or week, each person's counts, and the latest
// stories (a request with the save that kept its draft) with their steps, grades and trace
// links. On a phone a story opens in its card; on a desktop the picked story shows in a
// panel beside the list, the first one to begin with. The week's numbers and the graders
// live on the admin's dashboard (AdminPage), as the design moved them. A person
// picked shows only their stories, a category only the stories that came to it, and a
// request looked up by id its whole story. Metadata only, except a request that may show in
// full: the admin's own, or from someone who accepted agreement v3
// (src/ava/activity/details.py, RequestDetails). So a category finds only those requests.
import { RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { DAY_HOURS, WEEK_HOURS, fixEntry, loadActivity, type Activity, type FixTarget } from '@/lib/activity'
import { buildStories } from '@/lib/activityStories'
import { colorOf, INCOME_CATEGORIES, SPENDING_CATEGORIES } from '@/lib/categories'
import { failureMessage } from '@/lib/failure'
import type { EntryChanges } from '@/lib/types'
import ActivityFilters from '@/components/admin/ActivityFilters.vue'
import ActivityPhoneHeader from '@/components/admin/ActivityPhoneHeader.vue'
import PeopleSummary from '@/components/admin/PeopleSummary.vue'
import RequestPanel from '@/components/admin/RequestPanel.vue'
import RequestRow from '@/components/admin/RequestRow.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import EntryFormPanel from '@/components/entries/EntryFormPanel.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'

const DAY = DAY_HOURS
const WEEK = WEEK_HOURS
const KINDS = ['ask', 'draft', 'confirm', 'attach']

const { t } = useI18n()
const hours = ref(DAY)
const kind = ref('')
const onlyProblems = ref(false)
const person = ref('') // one person's user id, or '' for everyone
const category = ref('') // one category, or '' for every category
const lookedUp = ref('') // a request id looked up, or '' for the list
const activity = ref<Activity | null>(null)
const fixing = ref<FixTarget | null>(null) // the saved entry the admin is fixing
const isLoading = ref(true)
const problem = ref('')

const windows = computed(() => [
  { value: DAY, label: t('activity.hours.day') },
  { value: WEEK, label: t('activity.hours.week') },
])
const kinds = computed(() => [
  { value: '', label: t('activity.allKinds') },
  ...KINDS.map((value) => ({ value, label: t(`activity.kinds.${value}`) })),
])
// Anyone can be picked, by name where they show by one (the admin), else by their tag.
const people = computed(() => [
  { value: '', label: t('activity.everyone') },
  ...(activity.value?.people ?? []).map((row) => ({ value: row.user_id, label: row.person?.display_name ?? row.who })),
])
const categories = computed(() => [
  { value: '', label: t('common.allCategories') },
  ...[...SPENDING_CATEGORIES, ...INCOME_CATEGORIES].map((value) => ({ value, label: value, color: colorOf(value) })),
])
const stories = computed(() => buildStories(activity.value?.requests ?? []))
const isLookupOpen = ref(false)
const CLOSED = 'closed' // every card closed on a phone
const openId = ref('') // the story open: its request id, '' for the first, or CLOSED
const openStory = computed(() =>
  openId.value === '' ? stories.value[0] : stories.value.find((story) => story.request.request_id === openId.value),
)
// The desktop's panel always shows a story: the open one, else the first.
const panelStory = computed(() => openStory.value ?? stories.value[0])

function toggle(requestId: string): void {
  openId.value = openStory.value?.request.request_id === requestId ? CLOSED : requestId
}

async function load(): Promise<void> {
  isLoading.value = true
  try {
    openId.value = ''
    activity.value = await loadActivity({
      hours: hours.value,
      kind: kind.value,
      onlyProblems: onlyProblems.value,
      userId: person.value || undefined,
      requestId: lookedUp.value || undefined,
      category: category.value || undefined,
    })
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isLoading.value = false
  }
}

async function saveFix(changes: EntryChanges): Promise<void> {
  if (!fixing.value) return
  await fixEntry(fixing.value, changes)
  fixing.value = null
  await load()
}

onMounted(load)
watch([hours, kind, onlyProblems, person, category, lookedUp], load)
</script>

<template>
  <div class="flex flex-col gap-4 md:gap-6">
    <ActivityPhoneHeader v-model:lookup-open="isLookupOpen" />
    <p class="m-0 -mt-2 max-w-[720px] text-[15px] leading-normal text-muted max-md:hidden">{{ $t('activity.note') }}</p>
    <ActivityFilters
      v-model:hours="hours"
      v-model:kind="kind"
      v-model:person="person"
      v-model:category="category"
      v-model:only-problems="onlyProblems"
      v-model:looked-up="lookedUp"
      :windows="windows"
      :kinds="kinds"
      :people="people"
      :categories="categories"
      :is-loading="isLoading"
      :is-lookup-open="isLookupOpen"
      @refresh="load"
    />
    <ErrorState v-if="problem" :title="$t('activity.loadFailed')" :note="problem" @retry="load" />
    <LoadingBlock v-else-if="isLoading && !activity" kind="rows" />
    <div
      v-else-if="activity"
      class="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] xl:gap-7"
      :class="isLoading ? 'refreshing' : ''"
    >
      <div class="flex min-w-0 flex-col gap-6">
        <PeopleSummary :people="activity.people" :picked="person" @pick="person = $event" />
        <section class="flex flex-col gap-2.5 md:gap-3">
          <h2 class="m-0 text-[22px]">{{ $t('activity.requestsTitle') }}</h2>
          <EmptyState
            v-if="!activity.requests.length"
            :title="onlyProblems ? $t('activity.emptyProblems') : $t('activity.empty')"
          >
            <template #action>
              <button class="btn btn-sm btn-quiet dc-breathe-navy h-11" @click="load">
                <RefreshCw class="size-4" aria-hidden="true" />{{ $t('activity.refresh') }}
              </button>
            </template>
          </EmptyState>
          <ul
            v-else
            class="m-0 flex list-none flex-col gap-2.5 p-0 md:card md:gap-0 md:overflow-hidden md:rounded-[22px]"
          >
            <RequestRow
              v-for="story in stories"
              :key="story.request.request_id"
              :request="story.request"
              :save="story.save"
              :traces-url="activity.traces_url"
              :is-open="story === openStory"
              @toggle="toggle(story.request.request_id)"
              @fix="fixing = $event"
            />
          </ul>
        </section>
      </div>
      <RequestPanel
        v-if="panelStory"
        class="max-md:hidden"
        :request="panelStory.request"
        :save="panelStory.save"
        :traces-url="activity.traces_url"
        @fix="fixing = $event"
      />
    </div>
    <EntryFormPanel
      v-if="fixing"
      :entry="fixing.entry"
      :kicker="$t('activity.fix.kicker')"
      :title="$t('activity.fix.title', { name: fixing.entry.transaction_name })"
      :note="$t('activity.fix.note', { owner: fixing.owner })"
      :save-label="$t('activity.fix.save')"
      :can-change-kind="false"
      :save="saveFix"
      @close="fixing = null"
    />
  </div>
</template>
