<script setup lang="ts">
// The daily summary (D42). On Telegram: the time and an on/off switch (board Account), and a
// preview of today so far in the bot's own words. Loaded on its own, so the rest of Account shows even if Yosan
// is slow to answer.
// On WhatsApp it comes with the person's first message of the day, as Yosan never writes first
// there (W1), so someone whose only chat is WhatsApp has no time to choose (D118).
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson, postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'
import SettingRow from './SettingRow.vue'

interface SummarySettings {
  is_enabled: boolean
  at: string // "00:01"
}

defineProps<{ isOnWhatsapp?: boolean }>()
const { t } = useI18n()
const settings = ref<SummarySettings | null>(null)
const problem = ref('')
const isOn = computed({
  get: () => settings.value?.is_enabled ?? false,
  set: (value: boolean) => void save({ is_enabled: value }),
})
const switchLabel = computed(() =>
  t('account.summaryIs', { state: t(`account.summaryStates.${isOn.value ? 'on' : 'off'}`) }),
)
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
  <SettingRow
    :label="$t('account.summary')"
    :note="$t(isOnWhatsapp ? 'account.summaryNoteWhatsApp' : 'account.summaryNote')"
    phone-note
    data-test="summary-row"
  >
    <div v-if="settings" class="flex shrink-0 items-center gap-2.5">
      <input
        v-if="settings.is_enabled && !isOnWhatsapp"
        type="time"
        class="h-[38px] w-[92px] rounded-xl border border-line bg-page px-2.5 text-[15px]"
        :value="settings.at"
        :aria-label="$t('account.summaryTime')"
        data-test="summary-time"
        @change="pickTime"
      />
      <ToggleSwitch v-model="isOn" :label="switchLabel" data-test="summary-switch" />
    </div>
    <template #below>
      <span v-if="problem" class="text-sm text-neg" role="alert">{{ problem }}</span>
      <button
        class="w-fit text-sm font-semibold text-plum-ink"
        :aria-expanded="preview !== null"
        data-test="summary-preview-toggle"
        @click="togglePreview"
      >
        {{ preview === null ? $t('account.summaryPreview') : $t('account.summaryPreviewHide') }}
      </button>
      <pre
        v-if="preview !== null"
        class="overflow-x-auto rounded-xl border border-line bg-sunk p-3 font-mono text-[13px] leading-snug whitespace-pre"
        data-test="summary-preview"
        >{{ preview }}</pre>
    </template>
  </SettingRow>
</template>
