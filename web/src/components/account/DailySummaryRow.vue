<script setup lang="ts">
// The daily summary on Telegram (D42): on or off, and at what time. Loaded on its own, so
// the rest of Account shows even if Yosan is slow to answer.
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

onMounted(async () => {
  try {
    settings.value = await getJson<SummarySettings>('/api/daily-summary')
  } catch (error) {
    problem.value = failureMessage(error)
  }
})
</script>

<template>
  <div
    class="flex flex-col gap-2.5 border-t border-line py-3.5 md:flex-row md:items-center md:gap-4"
    data-test="summary-row"
  >
    <span class="flex flex-1 flex-col">
      <span class="text-[17px]">{{ $t('account.summary') }}</span>
      <span class="text-sm text-muted">{{ $t('account.summaryNote') }}</span>
      <span v-if="problem" class="text-sm text-neg" role="alert">{{ problem }}</span>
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
</template>
