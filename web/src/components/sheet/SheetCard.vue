<script setup lang="ts">
// The Google Sheet card on its own page, SheetPage.vue (A6a, D62; boards SheetOff, SheetWalk*,
// SheetConnected, SheetConnectedSuccess, SheetLost, SheetPaused, SheetLoading, SheetError and
// their Desktop twins): the header as the Assets section's, the state's pill on its own row
// (with "Diperbarui …" beside it once written), then the state. Off: what it is and "Baca &
// nyalakan", which opens the sheet's notice. Agreed: the walkthrough (SheetWalkthrough).
// Connected or lost: SheetConnected, and while connected the Catatan tabs' switch
// (SheetEntriesSwitch, sheet 2.1). Ganti sheet and Putuskan are asked first (SheetConfirm);
// Ganti shows the walkthrough over the sheet still being written. The card shows only while
// assets are on, and not at all on a server without a Google key.
import { CircleAlert, CircleCheck, CirclePause, Sheet as SheetIcon, Clock } from 'lucide-vue-next'
import { computed, defineAsyncComponent, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import { dayAndTime } from '@/lib/month'
import { chooseSheet, fetchSheetNotice, loadSheet, sheetState } from '@/lib/sheet'
import ErrorState from '@/components/ui/ErrorState.vue'
import StatusToast from '@/components/ui/StatusToast.vue'
import SheetConnected from './SheetConnected.vue'
import SheetEntriesSwitch from './SheetEntriesSwitch.vue'
import SheetWalkthrough from './SheetWalkthrough.vue'

// Loaded when first opened, so the page itself loads less.
const NoticeOptIn = defineAsyncComponent(() => import('@/components/ui/NoticeOptIn.vue'))
const SheetConfirm = defineAsyncComponent(() => import('./SheetConfirm.vue'))

type Dialog = 'notice' | 'replace' | 'disconnect' | null

const { t, locale } = useI18n()
const dialog = ref<Dialog>(null)
const done = ref('') // "Sheet tersambung", "Sheet diputus…"
const { isBusy, problem, run } = useBusyAction()

const state = computed(() => sheetState.state)
const connection = computed(() => state.value?.connection ?? null)
const isShown = computed(() => !sheetState.isUnavailable && state.value?.assets_on !== false)
const showsSteps = computed(() => state.value?.is_on === true && (!connection.value || sheetState.isReplacing))
const updated = computed(() => {
  const written = connection.value?.written_at
  return written ? t('sheet.updated', { when: dayAndTime(written, locale.value) }) : t('sheet.notWrittenYet')
})

const switchOn = (noticeVersion: number): Promise<void> => chooseSheet(true, noticeVersion)

function switched(): void {
  dialog.value = null
  done.value = ''
}

function connected(): void {
  done.value = t('sheet.connectedToast')
}

function replace(): void {
  dialog.value = null
  done.value = ''
  sheetState.isReplacing = true
}

async function disconnect(): Promise<void> {
  const version = state.value?.notice_version
  if (version === undefined) return
  const isDone = await run(() => chooseSheet(false, version))
  if (!isDone) return
  dialog.value = null
  done.value = t('sheet.disconnected')
}

// Read again each time the card shows (connected on Telegram meanwhile, say); the two
// placements share the one read.
onMounted(() => void loadSheet())
</script>

<template>
  <section
    v-if="isShown"
    class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6"
    :aria-label="$t('sheet.title')"
    data-test="sheet-card"
  >
    <div class="flex items-center gap-3">
      <span class="grid size-[42px] shrink-0 place-items-center rounded-full bg-(--cat-teal-tint) text-pos">
        <SheetIcon class="size-5" aria-hidden="true" />
      </span>
      <span class="flex min-w-0 flex-1 flex-col">
        <span class="kicker">{{ $t('sheet.kicker') }}</span>
        <h2 class="m-0 text-xl">{{ $t('sheet.title') }}</h2>
      </span>
    </div>
    <ErrorState
      v-if="sheetState.hasFailed"
      :title="$t('sheet.loadError')"
      :note="$t('sheet.loadErrorNote')"
      @retry="loadSheet"
    />
    <div v-else-if="!state" class="flex flex-col gap-3" data-test="sheet-loading">
      <span role="status" class="sr-only">{{ $t('sheet.loading') }}</span>
      <span class="loading-bar h-2.5 w-[85%] rounded-[5px] bg-line" aria-hidden="true" />
      <span class="loading-bar h-2.5 w-3/5 rounded-[5px] bg-line" aria-hidden="true" />
      <span class="loading-bar h-12 rounded-2xl bg-sunk" aria-hidden="true" />
    </div>
    <template v-else>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2" data-test="sheet-status">
        <span v-if="showsSteps && !connection" class="chip h-auto bg-sunk py-1 text-[13px] text-muted">{{
          $t('sheet.pills.notConnected')
        }}</span>
        <span
          v-else-if="connection?.status === 'lost'"
          class="chip h-auto bg-(--cat-red-tint) py-1 text-[13px] text-(--cat-red-ink)"
          ><CircleAlert class="size-3.5" aria-hidden="true" />{{ $t('sheet.pills.lost') }}</span
        >
        <template v-else-if="connection">
          <span
            v-if="connection.status === 'paused'"
            class="chip h-auto bg-(--cat-gold-tint) py-1 text-[13px] text-(--cat-gold-ink)"
            ><CirclePause class="size-3.5" aria-hidden="true" />{{ $t('sheet.pills.paused') }}</span
          >
          <span v-else class="chip h-auto bg-(--cat-teal-tint) py-1 text-[13px] text-(--cat-teal-ink)"
            ><CircleCheck class="size-3.5" aria-hidden="true" />{{ $t('sheet.pills.connected') }}</span
          >
          <span class="flex items-center gap-2 text-sm text-muted" data-test="sheet-updated"
            ><Clock class="size-4" aria-hidden="true" />{{ updated }}</span
          >
        </template>
        <span v-else class="chip h-auto bg-sunk py-1 text-[13px] text-muted">{{ $t('sheet.pills.off') }}</span>
      </div>
      <StatusToast v-if="done" :text="done" />
      <template v-if="showsSteps">
        <SheetWalkthrough :address="state.address" @connected="connected" />
        <button
          v-if="sheetState.isReplacing"
          type="button"
          class="btn btn-quiet"
          data-test="keep-sheet"
          @click="sheetState.isReplacing = false"
        >
          {{ $t('sheet.steps.keepCurrent') }}
        </button>
      </template>
      <SheetConnected
        v-else-if="connection"
        :connection="connection"
        @replace="dialog = 'replace'"
        @disconnect="dialog = 'disconnect'"
      />
      <template v-else>
        <p class="m-0 text-sm leading-normal text-muted">{{ $t('sheet.offNote') }}</p>
        <button type="button" class="btn btn-primary" data-test="read-sheet-notice" @click="dialog = 'notice'">
          {{ $t('sheet.read') }}
        </button>
      </template>
      <SheetEntriesSwitch
        v-if="connection && !showsSteps && connection.status !== 'lost'"
        :is-on="state.entries_on"
        :notice-version="state.entries_notice_version"
      />
    </template>
    <NoticeOptIn
      v-if="dialog === 'notice'"
      words="sheet.optIn"
      :load="fetchSheetNotice"
      :choose="switchOn"
      @close="dialog = null"
      @switched="switched"
    />
    <SheetConfirm
      v-if="dialog === 'replace' || dialog === 'disconnect'"
      :kind="dialog"
      :busy="isBusy"
      :problem="problem"
      @close="dialog = null"
      @confirm="dialog === 'replace' ? replace() : disconnect()"
    />
  </section>
</template>
