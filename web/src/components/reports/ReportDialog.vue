<script setup lang="ts">
// "Laporkan / Usulkan" (D98): a sheet on a phone, a dialog on a desktop. The person picks a
// problem or an idea, writes it (up to 2,000 characters, counted as they type), and sends
// it with the page they were on. Yosan refuses a card or account number and a sixth report
// in a day, said under the button; once kept, the form thanks them and says where a reply
// would come. No screenshots, no free-text replies (D98).
import { Send } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import type { Option } from '@/lib/options'
import { MAX_REPORT_CHARS, REPORT_KINDS, reportFailure, sendReport, type ReportKind } from '@/lib/reports'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import SheetHead from '@/components/ui/SheetHead.vue'

const props = defineProps<{ page: string }>() // the path the form was opened on
const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const { isBusy, problem, run } = useBusyAction(reportFailure)
const kind = ref<ReportKind>('bug')
const text = ref('')
const isSent = ref(false)

const kinds = computed<Option<ReportKind>[]>(() =>
  REPORT_KINDS.map((value) => ({ value, label: t(`reports.kinds.${value}`) })),
)
const length = computed(() => text.value.trim().length)
const isTooLong = computed(() => length.value > MAX_REPORT_CHARS)
const canSend = computed(() => length.value > 0 && !isTooLong.value && !isBusy.value)

async function send(): Promise<void> {
  if (!canSend.value) return
  isSent.value = await run(() => sendReport(kind.value, text.value.trim(), props.page))
}
</script>

<template>
  <OverlayPanel kind="dialog" :label="$t('reports.title')" @close="emit('close')">
    <div class="flex flex-col gap-4 px-[22px] pt-3 pb-7 md:p-7">
      <SheetHead :title="$t('reports.title')" @close="emit('close')" />
      <template v-if="isSent">
        <p class="m-0 text-lg font-bold" role="status" data-test="report-sent">{{ $t('reports.sent') }}</p>
        <p class="m-0 text-[15px] leading-normal text-muted">{{ $t('reports.sentNote') }}</p>
        <button type="button" class="btn btn-quiet" @click="emit('close')">{{ $t('reports.close') }}</button>
      </template>
      <form v-else class="flex flex-col gap-4" @submit.prevent="send">
        <SegmentedControl v-model="kind" :options="kinds" :label="$t('reports.kindLabel')" stretch />
        <label class="flex flex-col gap-1.5">
          <span class="text-[15px] font-semibold">{{ $t(`reports.textLabel.${kind}`) }}</span>
          <textarea
            v-model="text"
            rows="5"
            class="field min-h-32 resize-y py-3 leading-normal"
            :placeholder="$t(`reports.textHint.${kind}`)"
            :aria-invalid="isTooLong"
            data-test="report-text"
          />
          <span
            class="self-end text-[13px]"
            :class="isTooLong ? 'font-semibold text-neg' : 'text-muted'"
            data-test="report-count"
          >
            {{
              isTooLong
                ? $t('reports.tooLong', { limit: MAX_REPORT_CHARS })
                : $t('reports.count', { n: length, limit: MAX_REPORT_CHARS })
            }}
          </span>
        </label>
        <p class="m-0 text-[13px] leading-[1.45] text-muted">{{ $t('reports.privacy') }}</p>
        <ProblemNote v-if="problem" :text="problem" />
        <div class="flex flex-col gap-2.5">
          <button
            type="submit"
            class="btn btn-primary"
            :disabled="!canSend"
            :aria-busy="isBusy"
            data-test="report-send"
          >
            <Send class="size-[18px]" aria-hidden="true" />
            <BusyLabel :busy="isBusy" :label="$t('reports.send')" :busy-label="$t('reports.sending')" />
          </button>
          <button type="button" class="btn btn-quiet" @click="emit('close')">{{ $t('reports.cancel') }}</button>
        </div>
      </form>
    </div>
  </OverlayPanel>
</template>
