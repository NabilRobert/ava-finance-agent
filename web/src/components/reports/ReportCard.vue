<script setup lang="ts">
// One report in the admin's inbox (D98): its kind, where and when it came from, the text,
// then the admin's controls: its status, a private note, and one fixed reply picked from
// those that fit its kind, shown in full so the admin reads what the person will. Once
// answered, the reply shows instead of the picker. The card only emits; the page saves.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { when } from '@/lib/approvals'
import type { Option } from '@/lib/options'
import { PAGES } from '@/lib/pages'
import {
  MAX_NOTE_CHARS,
  REPORT_STATUSES,
  type InboxReport,
  type ReplyKey,
  type ReportChange,
  type ReportStatus,
} from '@/lib/reports'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'

const props = defineProps<{ report: InboxReport; isBusy: boolean }>()
const emit = defineEmits<{ change: [change: ReportChange]; reply: [reply: ReplyKey] }>()
const { t } = useI18n()

// The note being written, reset whenever the saved one changes.
const note = ref(props.report.note ?? '')
watch(
  () => props.report.note,
  (saved) => (note.value = saved ?? ''),
)
const picked = ref<ReplyKey | null>(null)

const statuses = computed<Option<ReportStatus>[]>(() =>
  REPORT_STATUSES.map((value) => ({ value, label: t(`reports.statuses.${value}`) })),
)
const status = computed<ReportStatus>({
  get: () => props.report.status,
  set: (value) => emit('change', { status: value }),
})
// The page it was sent from, by its name in the navigation ("on Home"); a path no page has
// (an old address) shows as it is.
const pageName = computed(() => {
  const sentFrom = PAGES.find((candidate) => candidate.path === props.report.page)
  return sentFrom ? t(sentFrom.label) : props.report.page
})
const facts = computed(() =>
  [
    t(`reports.channels.${props.report.channel}`),
    pageName.value ? t('reports.onPage', { page: pageName.value }) : '',
    when(props.report.sent_at),
    t('reports.version', { version: props.report.app_version }),
  ]
    .filter(Boolean)
    .join(' · '),
)
const isNoteChanged = computed(() => note.value.trim() !== (props.report.note ?? ''))

function sendReply(): void {
  if (picked.value) emit('reply', picked.value)
}
</script>

<template>
  <article class="card flex flex-col gap-3.5 p-5 md:p-6" data-test="report-card">
    <div class="flex flex-wrap items-center gap-2">
      <span
        class="rounded-full px-2.5 py-1 text-[12px] font-bold"
        :class="report.kind === 'bug' ? 'bg-(--cat-red-tint) text-(--cat-red-ink)' : 'bg-sunk text-ink'"
        >{{ $t(`reports.kinds.${report.kind}`) }}</span
      >
      <span class="min-w-0 text-[13px] text-muted">{{ facts }}</span>
    </div>
    <p class="m-0 text-[15px] leading-normal whitespace-pre-wrap" data-test="report-text">{{ report.text }}</p>
    <SegmentedControl v-model="status" :options="statuses" :label="$t('reports.statusFilter')" dense />
    <label class="flex flex-col gap-1.5">
      <span class="text-sm font-semibold">{{ $t('reports.note') }}</span>
      <textarea
        v-model="note"
        rows="2"
        :maxlength="MAX_NOTE_CHARS"
        class="field resize-y py-2.5"
        :placeholder="$t('reports.notePlaceholder')"
        data-test="report-note"
      />
    </label>
    <button
      v-if="isNoteChanged"
      type="button"
      class="btn btn-quiet h-10 w-fit"
      :disabled="isBusy"
      data-test="save-note"
      @click="emit('change', { note: note.trim() })"
    >
      {{ $t('reports.saveNote') }}
    </button>
    <div v-if="report.reply" class="flex flex-col gap-1 rounded-2xl bg-sunk px-4 py-3" data-test="report-reply">
      <span class="text-[13px] font-semibold text-muted">{{
        $t('reports.replied', { when: when(report.replied_at ?? report.sent_at) })
      }}</span>
      <span class="text-sm">{{ $t(`reports.replies.${report.reply}`) }}</span>
    </div>
    <fieldset v-else class="m-0 flex flex-col gap-2 border-0 p-0">
      <legend class="mb-1 text-sm font-semibold">{{ $t('reports.reply') }}</legend>
      <span class="text-[13px] text-muted">{{ $t('reports.replyNote') }}</span>
      <label
        v-for="key in report.replies"
        :key="key"
        class="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-line px-3.5 py-2.5 text-sm"
        :class="picked === key ? 'border-brand bg-sunk' : ''"
      >
        <input v-model="picked" type="radio" :name="`reply-${report.report_id}`" :value="key" class="mt-1" />
        <span>{{ $t(`reports.replies.${key}`) }}</span>
      </label>
      <button
        type="button"
        class="btn btn-primary h-11 w-fit"
        :disabled="!picked || isBusy"
        data-test="send-reply"
        @click="sendReply"
      >
        {{ $t('reports.sendReply') }}
      </button>
    </fieldset>
  </article>
</template>
