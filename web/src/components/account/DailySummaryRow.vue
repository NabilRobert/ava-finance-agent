<script setup lang="ts">
// The daily summary on Telegram (D42): on or off, at what time, and a preview of today so
// far in the bot's own words. Loaded on its own, so the rest of Account shows even if Yosan
// is slow to answer.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson, postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import SegmentedControl from '@/components/SegmentedControl.vue'

interface SummarySettings {
  is_enabled: boolean
  at: string // "00:01"
}

const { t } = useI18n()
const settings = ref<SummarySettings | null>(null)
const problem = ref('')
type State = 'on' | 'off'
const states = computed(() =>
  (['on', 'off'] as State[]).map((value) => ({ value, label: t(`account.summaryStates.${value}`) })),
)
const state = computed<State>(() => (settings.value?.is_enabled ? 'on' : 'off'))
const preview = ref<string | null>(null)

async function save(change: Partial<SummarySettings>): Promise<void> {
  problem.value = ''
  try {
    settings.value = await postJson<SummarySettings>('/api/daily-summary', change)
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

function pickTime(event: Event): void {
  const at = (event.target as HTMLInputElement).value
  if (at && at !== settings.value?.at) void save({ at })
}

async function togglePreview(): Promise<void> {
  if (preview.value !== null) {
    preview.value = null
    return
  }
  problem.value = ''
  try {
    preview.value = (await getJson<{ text: string }>('/api/daily-summary/preview')).text
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

onMounted(async () => {
  try {
    settings.value = await getJson<SummarySettings>('/api/daily-summary')
  } catch (error) {
    problem.value = failureMessage(error)
  }
})
</script>

<template>
  <div class="flex flex-col gap-3 border-t border-line py-3.5" data-test="summary-row">
    <div class="flex flex-col gap-2.5 md:flex-row md:items-center md:gap-4">
      <span class="flex flex-1 flex-col items-start">
        <span class="text-[17px]">{{ $t('account.summary') }}</span>
        <span class="text-sm text-muted">{{ $t('account.summaryNote') }}</span>
        <span v-if="problem" class="text-sm text-neg" role="alert">{{ problem }}</span>
        <button
          class="mt-1 text-sm text-brand-ink underline-offset-2 hover:underline"
          :aria-expanded="preview !== null"
          data-test="summary-preview-toggle"
          @click="togglePreview"
        >
          {{ preview === null ? $t('account.summaryPreview') : $t('account.summaryPreviewHide') }}
        </button>
      </span>
      <div v-if="settings" class="flex items-center gap-2.5">
        <input
          v-if="settings.is_enabled"
          type="time"
          class="h-10 rounded-xs border border-line bg-card px-2.5 text-[15px]"
          :value="settings.at"
          :aria-label="$t('account.summaryTime')"
          data-test="summary-time"
          @change="pickTime"
        />
        <SegmentedControl
          :model-value="state"
          :options="states"
          :label="$t('account.summary')"
          @update:model-value="(value) => save({ is_enabled: value === 'on' })"
        />
      </div>
    </div>
    <pre
      v-if="preview !== null"
      class="overflow-x-auto rounded-xs border border-line bg-sunk p-3 font-mono text-[13px] leading-snug whitespace-pre"
      data-test="summary-preview"
      >{{ preview }}</pre>
  </div>
</template>
