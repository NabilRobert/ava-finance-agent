<script setup lang="ts">
// A connected sheet (boards SheetConnected, SheetPaused, SheetLost): Buka sheet, its
// language, Perbarui sekarang, and Ganti sheet or Putuskan, each asked first by the card.
// Paused (Google refused Yosan's own request) or Google failing for a day says so above. A
// lost sheet (not found or no edit access) says what to fix; lost and paused both offer Coba
// lagi: one write now. Under Buka sheet, a lock note says the sheet is read-only: Yosan
// never reads it back and writes over edits.
import { ExternalLink, RefreshCw, RotateCw, Repeat2, Unlink } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { offeredLangs } from '@/i18n'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import { LANG_NAMES, type Lang } from '@/lib/preferences'
import { changeSheet, isGoogleDown, refreshSheet, retrySheet, type SheetConnection } from '@/lib/sheet'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import NoteBox from '@/components/ui/NoteBox.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import StatusToast from '@/components/ui/StatusToast.vue'

const props = defineProps<{ connection: SheetConnection }>()
defineEmits<{ replace: []; disconnect: [] }>()
const { t } = useI18n()
const { isBusy, problem, run } = useBusyAction()
const said = ref('') // what the last tap did: "Sheet kamu diperbarui sekarang."
const notice = ref('') // why it didn't: updated less than a minute ago

const isLost = computed(() => props.connection.status === 'lost')
const isPaused = computed(() => props.connection.status === 'paused')
const canRetry = computed(() => isLost.value || isPaused.value)
const languages = computed(() => offeredLangs.value.map((value) => ({ value, label: LANG_NAMES[value] })))
const lostText = computed(() =>
  props.connection.lost_reason === 'forbidden' ? t('sheet.lostForbidden') : t('sheet.lostNotFound'),
)

function clearNotes(): void {
  said.value = ''
  notice.value = ''
}

async function refresh(): Promise<void> {
  clearNotes()
  await run(async () => {
    if (await refreshSheet()) said.value = t('sheet.refreshing')
    else notice.value = t('sheet.refreshedRecently')
  })
}

async function pickLanguage(language: Lang): Promise<void> {
  clearNotes()
  await run(() => changeSheet({ language }))
}

// Still refused, the lost or paused message stays and the answer says what's wrong now.
async function retry(): Promise<void> {
  clearNotes()
  await run(async () => {
    const answer = await retrySheet()
    if (answer.status === 'connected') said.value = t('sheet.back')
    else if (answer.status === 'paused') notice.value = t('sheet.stillPaused')
    else if (answer.problem === 'google_busy') notice.value = t('sheet.googleBusy')
    else notice.value = answer.problem === 'viewer_only' ? t('sheet.lostForbidden') : t('sheet.lostNotFound')
  })
}
</script>

<template>
  <div class="flex flex-col gap-3.5">
    <NoteBox v-if="isLost" kind="alert" warn :text="lostText" data-test="sheet-lost" />
    <NoteBox v-else-if="isPaused" kind="info" :text="$t('sheet.paused')" data-test="sheet-paused" />
    <NoteBox
      v-else-if="isGoogleDown(connection)"
      kind="clock"
      :text="$t('sheet.googleDown')"
      data-test="sheet-google-down"
    />
    <button
      v-if="canRetry"
      type="button"
      class="btn btn-primary"
      :disabled="isBusy"
      :aria-busy="isBusy"
      data-test="retry-sheet"
      @click="retry"
    >
      <BusyLabel :busy="isBusy" :label="$t('sheet.retry')" :busy-label="$t('sheet.retrying')"
        ><RotateCw class="size-[18px]" aria-hidden="true"
      /></BusyLabel>
    </button>
    <template v-if="!isLost">
      <a
        :href="connection.link"
        target="_blank"
        rel="noopener noreferrer"
        class="btn btn-primary no-underline"
        data-test="open-sheet"
        >{{ $t('sheet.open') }}<ExternalLink class="size-[18px]" aria-hidden="true"
      /></a>
      <NoteBox kind="lock" :text="$t('sheet.readOnly')" data-test="sheet-read-only" />
      <div class="flex flex-col gap-1.5">
        <span class="field-label">{{ $t('sheet.language') }}</span>
        <SegmentedControl
          :model-value="connection.language"
          :options="languages"
          :label="$t('sheet.language')"
          dense
          stretch
          @update:model-value="pickLanguage"
        />
      </div>
      <button
        v-if="!isPaused"
        type="button"
        class="btn btn-quiet"
        :disabled="isBusy"
        data-test="refresh-sheet"
        @click="refresh"
      >
        <RefreshCw class="size-[18px]" aria-hidden="true" />{{ $t('sheet.refresh') }}
      </button>
    </template>
    <StatusToast v-if="said" :text="said" />
    <NoteBox v-if="notice" kind="info" :text="notice" />
    <ProblemNote v-if="problem" :text="problem" />
    <!-- On a phone each button takes its own width (flex-auto), so the second drops under
         the first as soon as they don't fit, rather than squeezing both. -->
    <div class="button-row">
      <button
        type="button"
        class="btn btn-quiet flex-1 max-md:flex-auto"
        data-test="replace-sheet"
        @click="$emit('replace')"
      >
        <Repeat2 class="size-[18px]" aria-hidden="true" />{{ $t('sheet.replace') }}
      </button>
      <button
        type="button"
        class="btn flex-1 bg-transparent font-bold text-neg max-md:flex-auto"
        data-test="disconnect-sheet"
        @click="$emit('disconnect')"
      >
        <Unlink class="size-[18px]" aria-hidden="true" />{{ $t('sheet.disconnect') }}
      </button>
    </div>
  </div>
</template>
