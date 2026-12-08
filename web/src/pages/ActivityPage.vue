<script setup lang="ts">
// "Proses Yosan", for the admin only (D33): what Yosan did over the last day or week, as
// numbers, each grader's pass rate, each person's counts, and the latest stories (a request
// with the save that kept its draft) with their steps, grades and trace links. A person
// picked shows only their stories, a category only the stories that came to it, and a
// request looked up by id its whole story. Metadata only, except a request that may show in
// full: the admin's own, or from someone who accepted agreement v3
// (src/ava/activity_details.py, RequestDetails). So a category finds only those requests.
import { RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { fixEntry, loadActivity, type Activity, type FixTarget } from '@/lib/activity'
import { buildStories } from '@/lib/activityStories'
import { colorOf, INCOME_CATEGORIES, SPENDING_CATEGORIES } from '@/lib/categories'
import { failureMessage } from '@/lib/failure'
import type { EntryChanges } from '@/lib/types'
import ActivityStats from '@/components/admin/ActivityStats.vue'
import GraderRates from '@/components/admin/GraderRates.vue'
import PeopleSummary from '@/components/admin/PeopleSummary.vue'
import RequestLookup from '@/components/admin/RequestLookup.vue'
import RequestRow from '@/components/admin/RequestRow.vue'
import EntryFormPanel from '@/components/entries/EntryFormPanel.vue'
import ErrorState from '@/components/ErrorState.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import PickerMenu from '@/components/PickerMenu.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ToggleSwitch from '@/components/ToggleSwitch.vue'

const DAY = 24
const WEEK = 24 * 7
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
// Only people who show by name can be picked: everyone else is a tag, with no id sent here.
const people = computed(() => [
  { value: '', label: t('activity.everyone') },
  ...(activity.value?.people ?? []).flatMap((row) =>
    row.person ? [{ value: row.person.user_id, label: row.person.display_name ?? row.who }] : [],
  ),
])
const categories = computed(() => [
  { value: '', label: t('common.allCategories') },
  ...[...SPENDING_CATEGORIES, ...INCOME_CATEGORIES].map((value) => ({ value, label: value, color: colorOf(value) })),
])
const stories = computed(() => buildStories(activity.value?.requests ?? []))
const windowLabel = computed(() => (hours.value === DAY ? t('activity.hours.day') : t('activity.hours.week')))

async function load(): Promise<void> {
  isLoading.value = true
  try {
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
  <div class="flex flex-col gap-7">
    <p class="m-0 max-w-[720px] text-base text-muted">{{ $t('activity.note') }}</p>
    <div class="flex flex-wrap items-center gap-3 md:gap-4">
      <SegmentedControl v-model="hours" :options="windows" :label="$t('activity.window')" />
      <PickerMenu v-model="kind" class="min-w-44" :options="kinds" :label="$t('activity.allKinds')" />
      <PickerMenu v-model="person" class="min-w-44" :options="people" :label="$t('activity.person')" />
      <PickerMenu v-model="category" class="min-w-44" :options="categories" :label="$t('common.category')" />
      <label class="flex items-center gap-2.5 text-[15px]">
        <ToggleSwitch v-model="onlyProblems" :label="$t('activity.onlyProblems')" />
        {{ $t('activity.onlyProblems') }}
      </label>
      <button class="btn btn-quiet md:ml-auto" :disabled="isLoading" :aria-busy="isLoading" @click="load">
        <RefreshCw class="size-4" :class="isLoading ? 'animate-spin' : ''" aria-hidden="true" />{{
          $t('activity.refresh')
        }}
      </button>
    </div>
    <RequestLookup v-model="lookedUp" />
    <ErrorState v-if="problem" :title="$t('activity.loadFailed')" :note="problem" @retry="load" />
    <LoadingBlock v-else-if="isLoading && !activity" kind="rows" />
    <template v-else-if="activity">
      <ActivityStats :activity="activity" :window-label="windowLabel" />
      <div class="grid gap-8 xl:grid-cols-[minmax(0,1fr)_320px]">
        <section class="flex flex-col gap-3">
          <h2 class="m-0 text-xl font-semibold">{{ $t('activity.requestsTitle') }}</h2>
          <p v-if="!activity.requests.length" class="m-0 text-muted">
            {{ onlyProblems ? $t('activity.emptyProblems') : $t('activity.empty') }}
          </p>
          <ul v-else class="m-0 list-none overflow-hidden rounded-xs border border-line bg-card p-0">
            <RequestRow
              v-for="story in stories"
              :key="story.request.request_id"
              :request="story.request"
              :save="story.save"
              :traces-url="activity.traces_url"
              @fix="fixing = $event"
            />
          </ul>
        </section>
        <div class="flex flex-col gap-8">
          <PeopleSummary :people="activity.people" :picked="person" @pick="person = $event" />
          <GraderRates :rates="activity.summary.grades" />
        </div>
      </div>
    </template>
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
