<script setup lang="ts">
// A versioned notice to agree to before switching a feature on (boards AsetOptIn, AsetOptInEn,
// AsetOptInJa, AsetOptInSaving, AsetOptInError, SheetNotice): the notice (D51, D62), fetched
// in the language picked on its ID / EN / JA tabs, which the whole dialog then speaks; its
// version; and Switch on or Not now. Switching on records the version shown, so nobody
// switches on under a notice they didn't see. If it fails nothing changes, and it says so
// with a retry. `words` is the feature's own messages (`assets.optIn`, `sheet.optIn`), all
// with the same keys; `load` and `choose` are its calls.
import { Power } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { loadLanguage, offeredLangs } from '@/i18n'
import type { Lang } from '@/lib/preferences'
import AgreementText from '@/components/agreement/AgreementText.vue'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import SheetHead from '@/components/ui/SheetHead.vue'

export interface Notice {
  version: number
  language: Lang
  text: string // Markdown, read like the agreement's (lib/agreement.ts)
}

const LOADING_ROWS = 3

const props = defineProps<{
  words: string
  load: (language: Lang) => Promise<Notice>
  choose: (noticeVersion: number) => Promise<void>
}>()
const emit = defineEmits<{ close: []; switched: [] }>()
const { t, locale } = useI18n()
const lang = ref<Lang>(locale.value)
const notice = ref<Notice | null>(null)
const hasLoadFailed = ref(false)
const isSaving = ref(false)
const hasSaveFailed = ref(false)
const langs = computed(() => offeredLangs.value.map((value) => ({ value, label: value.toUpperCase() })))

// The dialog's own words in the notice's language, not only the interface's.
const said = (key: string, params: Record<string, unknown> = {}): string =>
  t(`${props.words}.${key}`, params, { locale: lang.value })

async function show(): Promise<void> {
  hasLoadFailed.value = false
  try {
    const [shown] = await Promise.all([props.load(lang.value), loadLanguage(lang.value)])
    notice.value = shown
  } catch {
    hasLoadFailed.value = true
  }
}

async function switchOn(): Promise<void> {
  if (!notice.value) return
  isSaving.value = true
  hasSaveFailed.value = false
  try {
    await props.choose(notice.value.version)
    emit('switched')
  } catch {
    hasSaveFailed.value = true
  } finally {
    isSaving.value = false
  }
}

onMounted(show)
watch(lang, show)
</script>

<template>
  <OverlayPanel :label="said('title')" kind="dialog" @close="emit('close')">
    <div class="flex flex-col gap-4 px-5 pt-3 pb-6 md:p-7" :lang="lang">
      <SheetHead :title="said('title')" @close="emit('close')" />
      <span v-if="notice" class="kicker -mt-2">{{ said('kicker', { version: notice.version }) }}</span>
      <ErrorState v-if="hasSaveFailed" :title="said('failed')" :note="said('failedNote')" @retry="switchOn" />
      <ErrorState v-if="hasLoadFailed" :title="said('unavailable')" :note="said('unavailableNote')" @retry="show" />
      <div
        v-else-if="notice"
        class="max-h-[42dvh] overflow-y-auto rounded-[18px] bg-sunk px-4 py-3.5"
        data-test="notice"
      >
        <AgreementText :text="notice.text" small />
      </div>
      <LoadingBlock v-else kind="rows" :rows="LOADING_ROWS" />
      <div class="flex items-center justify-between gap-3">
        <span class="text-[13px] text-muted">{{ notice ? said('version', { version: notice.version }) : '' }}</span>
        <SegmentedControl v-model="lang" :options="langs" :label="said('language')" dense />
      </div>
      <div class="flex flex-col gap-2.5">
        <button
          v-if="!hasSaveFailed"
          type="button"
          class="btn btn-primary"
          :disabled="!notice || isSaving"
          :aria-busy="isSaving"
          data-test="switch-on"
          @click="switchOn"
        >
          <Power class="size-[18px]" aria-hidden="true" />
          <BusyLabel :busy="isSaving" :label="said('switchOn')" :busy-label="said('switching')" />
        </button>
        <button type="button" class="btn btn-quiet" data-test="not-now" @click="emit('close')">
          {{ said('later') }}
        </button>
      </div>
    </div>
  </OverlayPanel>
</template>
