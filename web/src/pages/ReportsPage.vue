<script setup lang="ts">
// Admin → Reports (D98): the problems and ideas people sent, and the sign-in codes reported
// from code emails (D97), newest first, picked by kind and status or found by the
// reference a person quotes, with how many are new. Each card changes its status or note,
// or sends one reply; the list then loads again, so the badge and the order stay true. What
// Yosan refuses is said on the card it was about.
// Shown only while REPORTS_ON is on; for the admin only (pages.ts).
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import type { Option } from '@/lib/options'
import {
  INBOX_KINDS,
  REPORT_STATUSES,
  changeReport,
  loadInbox,
  replyFailure,
  replyToReport,
  type Inbox,
  type InboxFilter,
  type InboxKind,
  type ReportChange,
  type ReportReply,
  type ReportStatus,
} from '@/lib/reports'
import ReportCard from '@/components/reports/ReportCard.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'

const { t } = useI18n()
const kind = ref<InboxKind | ''>('')
const status = ref<ReportStatus | ''>('')
const reference = ref('') // set when the admin presses Enter or leaves the box, not per key
const inbox = ref<Inbox | null>(null)
const isLoading = ref(true)
const hasFailed = ref(false)
const { isBusy, problem, run } = useBusyAction(replyFailure)
const savingId = ref('') // the report last changed or answered: `problem` is about it

const kinds = computed<Option<InboxKind | ''>[]>(() => [
  { value: '', label: t('reports.all') },
  ...INBOX_KINDS.map((value) => ({ value, label: t(`reports.kinds.${value}`) })),
])
const statuses = computed<Option<ReportStatus | ''>[]>(() => [
  { value: '', label: t('reports.all') },
  ...REPORT_STATUSES.map((value) => ({ value, label: t(`reports.statuses.${value}`) })),
])
const filter = computed<InboxFilter>(() => ({ kind: kind.value, status: status.value, reference: reference.value }))

async function load(): Promise<void> {
  isLoading.value = true
  hasFailed.value = false
  try {
    inbox.value = await loadInbox(filter.value)
  } catch {
    hasFailed.value = true
  } finally {
    isLoading.value = false
  }
}

async function change(reportId: string, reportChange: ReportChange): Promise<void> {
  savingId.value = reportId
  if (await run(() => changeReport(reportId, reportChange))) await load()
}

async function reply(reportId: string, answer: ReportReply): Promise<void> {
  savingId.value = reportId
  if (await run(() => replyToReport(reportId, answer))) await load()
}

onMounted(load)
watch(filter, load)
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex flex-wrap items-center gap-3">
      <SegmentedControl v-model="kind" :options="kinds" :label="$t('reports.kindFilter')" dense scrolls-on-phone />
      <SegmentedControl
        v-model="status"
        :options="statuses"
        :label="$t('reports.statusFilter')"
        dense
        scrolls-on-phone
      />
      <input
        v-model.lazy="reference"
        type="search"
        class="field h-10 w-40"
        :aria-label="$t('reports.findReference')"
        :placeholder="$t('reports.findReference')"
        data-test="reference-filter"
      />
      <span
        v-if="inbox && inbox.new_count > 0"
        class="rounded-full bg-brand px-3 py-1 text-[13px] font-bold text-on-brand"
        data-test="new-count"
        >{{ $t('reports.newCount', { n: inbox.new_count }) }}</span
      >
    </div>
    <LoadingBlock v-if="isLoading && !inbox" kind="rows" />
    <ErrorState
      v-else-if="hasFailed"
      :title="$t('reports.loadFailed')"
      :note="$t('reports.loadFailedNote')"
      @retry="load"
    />
    <EmptyState v-else-if="inbox && inbox.reports.length === 0" :title="$t('reports.empty')">
      {{ $t('reports.emptyNote') }}
    </EmptyState>
    <div v-else-if="inbox" class="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <ReportCard
        v-for="report in inbox.reports"
        :key="report.report_id"
        :report="report"
        :is-busy="isBusy"
        :problem="report.report_id === savingId ? problem : ''"
        @change="change(report.report_id, $event)"
        @reply="reply(report.report_id, $event)"
      />
    </div>
  </div>
</template>
