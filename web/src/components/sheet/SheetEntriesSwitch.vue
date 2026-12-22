<script setup lang="ts">
// The Catatan tabs' own switch on a connected sheet (sheet 2.1, section 2, D49): off until
// switched on under its own notice, so nobody connected before re-accepts anything.
// Switching on opens the notice (NoticeOptIn); switching off needs no notice, and what is
// already written stays in the sheet.
import { defineAsyncComponent, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import { chooseEntries, fetchEntriesNotice } from '@/lib/sheet'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import StatusToast from '@/components/ui/StatusToast.vue'
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'

const NoticeOptIn = defineAsyncComponent(() => import('@/components/ui/NoticeOptIn.vue'))

const props = defineProps<{ isOn: boolean; noticeVersion: number }>()
const { t } = useI18n()
const { isBusy, problem, run } = useBusyAction()
const isNoticeOpen = ref(false)
const said = ref('')

const switchOn = (noticeVersion: number): Promise<void> => chooseEntries(true, noticeVersion)

function switched(): void {
  isNoticeOpen.value = false
  said.value = t('sheet.entries.on')
}

async function toggle(wantsOn: boolean): Promise<void> {
  said.value = ''
  if (wantsOn) {
    isNoticeOpen.value = true
    return
  }
  if (isBusy.value) return
  const isDone = await run(() => chooseEntries(false, props.noticeVersion))
  if (isDone) said.value = t('sheet.entries.off')
}
</script>

<template>
  <div class="flex flex-col gap-2.5 border-t border-line pt-3.5" data-test="sheet-entries">
    <div class="flex items-center gap-3">
      <span class="flex min-w-0 flex-1 flex-col gap-0.5">
        <span class="font-bold">{{ $t('sheet.entries.title') }}</span>
        <span class="text-sm leading-normal text-muted">{{ $t('sheet.entries.note') }}</span>
      </span>
      <ToggleSwitch
        :model-value="isOn"
        :label="$t('sheet.entries.switchLabel')"
        data-test="entries-switch"
        @update:model-value="toggle"
      />
    </div>
    <StatusToast v-if="said" :text="said" />
    <ProblemNote v-if="problem" :text="problem" />
    <NoticeOptIn
      v-if="isNoticeOpen"
      words="sheet.entriesOptIn"
      :load="fetchEntriesNotice"
      :choose="switchOn"
      @close="isNoticeOpen = false"
      @switched="switched"
    />
  </div>
</template>
