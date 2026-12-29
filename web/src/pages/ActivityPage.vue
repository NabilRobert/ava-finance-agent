<script setup lang="ts">
// "Proses Yosan", for the admin only (D33; boards Activity, DesktopActivity and their
// states): what Yosan did over the last day or week, each person's counts, and the latest
// stories (a request with the save that kept its draft) with their steps, grades and trace
// links (components/admin/RequestStories.vue). Older requests are on the Logs page (D101),
// which the header links to. The week's numbers and the graders
// live on the admin's dashboard (AdminPage), as the design moved them. A person
// picked shows only their stories, a category only the stories that came to it, and a
// request looked up by id its whole story. Metadata only, except a request that may show in
// full: the admin's own, or from someone who accepted agreement v3
// (src/ava/activity/details.py, RequestDetails). So a category finds only those requests.
// Above the people, how many questions needed the AI (AiShareCard, D150).
import { RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { DAY_HOURS, WEEK_HOURS, loadActivity, type Activity, type Channel, type FixTarget } from '@/lib/activity'
import { failureMessage } from '@/lib/failure'
import { useRunChoices } from '@/lib/runChoices'
import ActivityFilters from '@/components/admin/ActivityFilters.vue'
import ActivityFixPanel from '@/components/admin/ActivityFixPanel.vue'
import ActivityPhoneHeader from '@/components/admin/ActivityPhoneHeader.vue'
import AiShareCard from '@/components/admin/AiShareCard.vue'
import PeopleSummary from '@/components/admin/PeopleSummary.vue'
import RequestStories from '@/components/admin/RequestStories.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'

const DAY = DAY_HOURS
const WEEK = WEEK_HOURS

const { t } = useI18n()
const hours = ref(DAY)
const kind = ref('')
const channel = ref<Channel | ''>('') // one channel, or '' for every channel
const onlyProblems = ref(false)
const onlyAi = ref(false) // only questions a model wrote or tried to write (D150)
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
const { kinds, channels, categories } = useRunChoices()
// Anyone can be picked, by name where they show by one (the admin), else by their tag.
const people = computed(() => [
  { value: '', label: t('activity.everyone') },
  ...(activity.value?.people ?? []).map((row) => ({ value: row.user_id, label: row.person?.display_name ?? row.who })),
])
const isLookupOpen = ref(false)

async function load(): Promise<void> {
  isLoading.value = true
  try {
    activity.value = await loadActivity({
      hours: hours.value,
      kind: kind.value,
      channel: channel.value,
      onlyProblems: onlyProblems.value,
      onlyAi: onlyAi.value,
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

async function afterFix(): Promise<void> {
  fixing.value = null
  await load()
}

onMounted(load)
watch([hours, kind, channel, onlyProblems, onlyAi, person, category, lookedUp], load)
</script>

<template>
  <div class="flex flex-col gap-4 md:gap-6">
    <ActivityPhoneHeader
      v-model:lookup-open="isLookupOpen"
      :title="$t('nav.activity')"
      :note="$t('admin.weekLink')"
      back-to="more"
      :back-label="$t('shell.backToMore')"
      has-logs-link
    />
    <p class="m-0 -mt-2 max-w-[720px] text-[15px] leading-normal text-muted max-md:hidden">{{ $t('activity.note') }}</p>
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
        <SegmentedControl v-model="hours" :options="windows" :label="$t('activity.window')" dense />
      </template>
    </ActivityFilters>
    <ErrorState v-if="problem" :title="$t('activity.loadFailed')" :note="problem" @retry="load" />
    <LoadingBlock v-else-if="isLoading && !activity" kind="rows" />
    <RequestStories
      v-else-if="activity"
      :requests="activity.requests"
      :traces-url="activity.traces_url"
      :is-refreshing="isLoading"
      @fix="fixing = $event"
    >
      <template #above>
        <AiShareCard :share="activity.ai_share" />
        <PeopleSummary :people="activity.people" :picked="person" @pick="person = $event" />
      </template>
      <template #title>
        <h2 class="m-0 text-[22px]">{{ $t('activity.requestsTitle') }}</h2>
      </template>
      <template #empty>
        <EmptyState :title="onlyProblems ? $t('activity.emptyProblems') : $t('activity.empty')">
          <template #action>
            <button class="btn btn-sm btn-quiet dc-breathe-navy h-11" @click="load">
              <RefreshCw class="size-4" aria-hidden="true" />{{ $t('activity.refresh') }}
            </button>
          </template>
        </EmptyState>
      </template>
    </RequestStories>
    <ActivityFixPanel v-if="fixing" :target="fixing" @close="fixing = null" @saved="afterFix" />
  </div>
</template>
