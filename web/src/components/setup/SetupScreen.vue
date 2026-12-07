<script setup lang="ts">
// The first setup after approval (D43): language, the currency spent in, the daily summary
// and the time zone. Every fixed choice is a button, so nobody types a value Yosan could
// misread; only the summary's time is a time field. "Later" keeps the defaults. Answered
// on Telegram first, it never shows here; either way the Account page changes it later.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { switchLang } from '@/i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import type { Currency } from '@/lib/money'
import { LANGS, type Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import BusyLabel from '@/components/BusyLabel.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'

type Zone = 'WIB' | 'WITA' | 'WIT' | 'JST'
type SummaryState = 'on' | 'off'
const LANGUAGE_NAMES: Record<Lang, string> = { id: 'Indonesia', en: 'English', ja: '日本語' }
const ZONES: Zone[] = ['WIB', 'WITA', 'WIT', 'JST']

const emit = defineEmits<{ done: [] }>()
const { t, locale } = useI18n()
const language = computed<Lang>({ get: () => locale.value as Lang, set: switchLang })
const currency = ref<Currency>(session.me?.home_currency ?? 'IDR')
const summary = ref<SummaryState>('on')
const at = ref('00:01')
const zone = ref<Zone>('WIB')
const problem = ref('')
const isSaving = ref(false)

const languages = LANGS.map((value) => ({ value, label: LANGUAGE_NAMES[value] }))
const currencies = computed(() =>
  (['IDR', 'JPY'] as Currency[]).map((value) => ({ value, label: t(`setup.currencies.${value}`) })),
)
const summaryStates = computed(() =>
  (['on', 'off'] as SummaryState[]).map((value) => ({ value, label: t(`setup.summaryStates.${value}`) })),
)
const zones = computed(() => ZONES.map((value) => ({ value, label: t(`setup.zones.${value}`) })))

async function send(answers: Record<string, unknown>): Promise<void> {
  problem.value = ''
  isSaving.value = true
  try {
    await postJson('/api/setup', answers)
    emit('done')
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isSaving.value = false
  }
}

function save(): Promise<void> {
  const isOn = summary.value === 'on'
  return send({
    language: language.value,
    home_currency: currency.value,
    is_summary_enabled: isOn,
    ...(isOn && at.value ? { summary_at: at.value } : {}),
    time_zone: zone.value,
  })
}
</script>

<template>
  <WelcomeLayout :kicker="$t('setup.kicker')" :head="$t('setup.head')">
    <p class="m-0 text-[17px] leading-normal">{{ $t('setup.intro') }}</p>
    <div class="flex flex-col gap-4" data-test="setup">
      <div class="flex flex-col gap-1.5" data-test="setup-language">
        <span class="text-[15px] font-semibold">{{ $t('setup.language') }}</span>
        <SegmentedControl v-model="language" :options="languages" :label="$t('setup.language')" stretch />
      </div>
      <div class="flex flex-col gap-1.5" data-test="setup-currency">
        <span class="text-[15px] font-semibold">{{ $t('setup.currency') }}</span>
        <span class="text-sm text-muted">{{ $t('setup.currencyNote') }}</span>
        <SegmentedControl v-model="currency" :options="currencies" :label="$t('setup.currency')" stretch />
      </div>
      <div class="flex flex-col gap-1.5" data-test="setup-summary">
        <span class="text-[15px] font-semibold">{{ $t('setup.summary') }}</span>
        <div class="flex items-center gap-2.5">
          <SegmentedControl v-model="summary" :options="summaryStates" :label="$t('setup.summary')" />
          <input
            v-if="summary === 'on'"
            v-model="at"
            type="time"
            class="h-10 rounded-xs border border-line bg-card px-2.5 text-[15px]"
            :aria-label="$t('setup.summaryTime')"
            data-test="setup-time"
          />
        </div>
      </div>
      <div class="flex flex-col gap-1.5" data-test="setup-zone">
        <span class="text-[15px] font-semibold">{{ $t('setup.timeZone') }}</span>
        <SegmentedControl v-model="zone" :options="zones" :label="$t('setup.timeZone')" stretch />
      </div>
    </div>
    <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
    <div class="flex flex-wrap gap-2">
      <button class="btn btn-primary" :disabled="isSaving" data-test="setup-save" @click="save">
        <BusyLabel :busy="isSaving" :label="$t('setup.save')" :busy-label="$t('setup.saving')" />
      </button>
      <button class="btn btn-quiet" :disabled="isSaving" data-test="setup-later" @click="send({})">
        {{ $t('setup.later') }}
      </button>
    </div>
  </WelcomeLayout>
</template>
