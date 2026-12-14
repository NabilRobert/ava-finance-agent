<script setup lang="ts">
// "Nyalakan Aset?" (boards AsetOptIn, AsetOptInEn, AsetOptInJa, AsetOptInSaving,
// AsetOptInError): the versioned assets notice (D51), fetched in the language picked on its
// ID / EN / JA tabs, which the whole sheet then speaks; its version; and Switch on or Not
// now. Switching on records the version shown, so nobody switches on under a notice they
// didn't see. If it fails nothing changes, and it says so with a retry.
import { Power } from 'lucide-vue-next'
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { loadLanguage } from '@/i18n'
import { chooseAssets, fetchNotice, type AssetsNotice } from '@/lib/assets'
import { LANGS, type Lang } from '@/lib/preferences'
import AgreementText from '@/components/agreement/AgreementText.vue'
import BusyLabel from '@/components/BusyLabel.vue'
import ErrorState from '@/components/ErrorState.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import OverlayPanel from '@/components/OverlayPanel.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SheetHead from '@/components/SheetHead.vue'

const LOADING_ROWS = 3

const emit = defineEmits<{ close: []; switched: [] }>()
const { t, locale } = useI18n()
const lang = ref<Lang>(locale.value)
const notice = ref<AssetsNotice | null>(null)
const hasLoadFailed = ref(false)
const isSaving = ref(false)
const hasSaveFailed = ref(false)
const langs = LANGS.map((value) => ({ value, label: value.toUpperCase() }))

// The sheet's own words in the notice's language, not only the interface's.
const said = (key: string, params: Record<string, unknown> = {}): string => t(key, params, { locale: lang.value })

async function load(): Promise<void> {
  hasLoadFailed.value = false
  try {
    const [shown] = await Promise.all([fetchNotice(lang.value), loadLanguage(lang.value)])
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
    await chooseAssets(true, notice.value.version)
    emit('switched')
  } catch {
    hasSaveFailed.value = true
  } finally {
    isSaving.value = false
  }
}

onMounted(load)
watch(lang, load)
</script>

<template>
  <OverlayPanel :label="said('assets.optIn.title')" kind="dialog" @close="emit('close')">
    <div class="flex flex-col gap-4 px-5 pt-3 pb-6 md:p-7" :lang="lang">
      <SheetHead :title="said('assets.optIn.title')" @close="emit('close')" />
      <span v-if="notice" class="kicker -mt-2">{{ said('assets.optIn.kicker', { version: notice.version }) }}</span>
      <ErrorState
        v-if="hasSaveFailed"
        :title="said('assets.optIn.failed')"
        :note="said('assets.optIn.failedNote')"
        @retry="switchOn"
      />
      <ErrorState
        v-if="hasLoadFailed"
        :title="said('assets.optIn.unavailable')"
        :note="said('assets.optIn.unavailableNote')"
        @retry="load"
      />
      <div
        v-else-if="notice"
        class="max-h-[42dvh] overflow-y-auto rounded-[18px] bg-sunk px-4 py-3.5"
        data-test="notice"
      >
        <AgreementText :text="notice.text" small />
      </div>
      <LoadingBlock v-else kind="rows" :rows="LOADING_ROWS" />
      <div class="flex items-center justify-between gap-3">
        <span class="text-[13px] text-muted">{{
          notice ? said('assets.optIn.version', { version: notice.version }) : ''
        }}</span>
        <SegmentedControl v-model="lang" :options="langs" :label="said('assets.optIn.language')" dense />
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
          <BusyLabel
            :busy="isSaving"
            :label="said('assets.optIn.switchOn')"
            :busy-label="said('assets.optIn.switching')"
          />
        </button>
        <button type="button" class="btn btn-quiet" data-test="not-now" @click="emit('close')">
          {{ said('assets.optIn.later') }}
        </button>
      </div>
    </div>
  </OverlayPanel>
</template>
