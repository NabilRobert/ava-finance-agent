<script setup lang="ts">
// "Proses Ava", for the admin only (D33): what Ava did over the last day or week, as
// numbers, each grader's pass rate, and the latest requests with their steps, grades and
// trace links. Metadata only, except a request that may show in full: the admin's own, or
// from someone who accepted agreement v3 (src/ava/activity_details.py, RequestDetails).
import { RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { loadActivity, type Activity } from '@/lib/activity'
import { failureMessage } from '@/lib/failure'
import ActivityStats from '@/components/admin/ActivityStats.vue'
import GraderRates from '@/components/admin/GraderRates.vue'
import RequestRow from '@/components/admin/RequestRow.vue'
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
const activity = ref<Activity | null>(null)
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
const windowLabel = computed(() => (hours.value === DAY ? t('activity.hours.day') : t('activity.hours.week')))

async function load(): Promise<void> {
  isLoading.value = true
  try {
    activity.value = await loadActivity({ hours: hours.value, kind: kind.value, onlyProblems: onlyProblems.value })
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isLoading.value = false
  }
}

onMounted(load)
watch([hours, kind, onlyProblems], load)
</script>

<template>
  <div class="flex flex-col gap-7">
    <p class="m-0 max-w-[720px] text-base text-muted">{{ $t('activity.note') }}</p>
    <div class="flex flex-wrap items-center gap-3 md:gap-4">
      <SegmentedControl v-model="hours" :options="windows" :label="$t('activity.window')" />
      <PickerMenu v-model="kind" class="min-w-44" :options="kinds" :label="$t('activity.allKinds')" />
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
              v-for="request in activity.requests"
              :key="request.request_id"
              :request="request"
              :traces-url="activity.traces_url"
            />
          </ul>
        </section>
        <GraderRates :rates="activity.summary.grades" />
      </div>
    </template>
  </div>
</template>
