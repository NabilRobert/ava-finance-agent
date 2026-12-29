<script setup lang="ts">
// The first setup after approval (D43): language, the currency spent in, the daily summary
// and the time zone. Every fixed choice is a button, so nobody types a value Yosan could
// misread; only the summary's time is a time field. "Later" keeps the defaults and goes in.
// Saved, the answers show checked off (SetupDone) before going in. Answered on Telegram
// first, it never shows here; either way the Account page changes it later.
import { ArrowRight } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { offeredLangs, switchLang } from '@/i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import { CURRENCIES, DEFAULT_CURRENCY, type Currency } from '@/lib/money'
import { LANG_NAMES, type Lang } from '@/lib/preferences'
import { mainChat } from '@/lib/person'
import { session } from '@/lib/session'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import ConfettiBurst from '@/components/brand/ConfettiBurst.vue'
import SetupDone, { type SetupAnswer } from './SetupDone.vue'
import SetupSteps from './SetupSteps.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

type Zone = 'WIB' | 'WITA' | 'WIT' | 'JST'
type SummaryState = 'on' | 'off'
const ZONES: Zone[] = ['WIB', 'WITA', 'WIT', 'JST']

const emit = defineEmits<{ done: [] }>()
const { t, locale } = useI18n()
const language = computed<Lang>({ get: () => locale.value, set: switchLang })
const currency = ref<Currency>(session.me?.home_currency ?? DEFAULT_CURRENCY)
const summary = ref<SummaryState>('on')
const at = ref('00:01')
const zone = ref<Zone>('WIB')
// On WhatsApp the summary comes with the day's first message, so there is no time to ask (D118).
const hasSummaryTime = computed(() => summary.value === 'on' && mainChat(session.me) !== 'whatsapp')
const problem = ref('')
const isSaving = ref(false)
const isSaved = ref(false)

const languages = computed(() => offeredLangs.value.map((value) => ({ value, label: LANG_NAMES[value] })))
const currencies = computed(() => CURRENCIES.map((value) => ({ value, label: t(`setup.currencies.${value}`) })))
const summaryStates = computed(() =>
  (['on', 'off'] as SummaryState[]).map((value) => ({ value, label: t(`setup.summaryStates.${value}`) })),
)
const zones = computed(() => ZONES.map((value) => ({ value, label: t(`setup.zones.${value}`) })))

// The saved answers as the success card reads them, in the form's order.
const answersShown = computed<SetupAnswer[]>(() => [
  { label: t('setup.language'), value: LANG_NAMES[language.value] },
  { label: t('setup.currency'), value: t(`setup.currencies.${currency.value}`) },
  { label: t('setup.summary'), value: summaryShown() },
  { label: t('setup.timeZone'), value: t(`setup.zones.${zone.value}`) },
])

function summaryShown(): string {
  const state = t(`setup.summaryStates.${summary.value}`)
  return hasSummaryTime.value && at.value ? t('setup.summaryAt', { state, time: at.value }) : state
}

// True once Ava has the answers.
async function send(answers: Record<string, unknown>): Promise<boolean> {
  problem.value = ''
  isSaving.value = true
  try {
    await postJson('/api/setup', answers)
    return true
  } catch (error) {
    problem.value = failureMessage(error)
    return false
  } finally {
    isSaving.value = false
  }
}

async function save(): Promise<void> {
  const isOn = summary.value === 'on'
  isSaved.value = await send({
    language: language.value,
    home_currency: currency.value,
    is_summary_enabled: isOn,
    ...(hasSummaryTime.value && at.value ? { summary_at: at.value } : {}),
    time_zone: zone.value,
  })
}

async function skip(): Promise<void> {
  if (await send({})) emit('done')
}
</script>

<template>
  <WelcomeLayout v-if="isSaved" hides-about-link :kicker="$t('setup.kicker')" :head="$t('setup.doneHead')" compact>
    <template #steps><SetupSteps is-done /></template>
    <template #head-after><ConfettiBurst class="top-1/2 -right-6" /></template>
    <p class="sr-only" role="status">{{ $t('setup.doneHead') }}</p>
    <SetupDone :answers="answersShown" @open="emit('done')" />
  </WelcomeLayout>
  <WelcomeLayout v-else hides-about-link :kicker="$t('setup.kicker')" :head="$t('setup.head')" compact>
    <template #steps><SetupSteps /></template>
    <p class="m-0 text-sm leading-normal text-muted">{{ $t('setup.intro') }}</p>
    <div class="card flex flex-col rounded-[22px] px-4 py-3.5 md:shadow-none md:p-0" data-test="setup">
      <div class="flex flex-col gap-[7px] border-b border-line pb-3" data-test="setup-language">
        <span class="setup-title"><span class="setup-number">1</span>{{ $t('setup.language') }}</span>
        <SegmentedControl v-model="language" :options="languages" :label="$t('setup.language')" stretch />
      </div>
      <div class="flex flex-col gap-[7px] border-b border-line py-3" data-test="setup-currency">
        <span class="setup-title"><span class="setup-number">2</span>{{ $t('setup.currency') }}</span>
        <span class="text-[13px] leading-[1.45] text-muted">{{ $t('setup.currencyNote') }}</span>
        <SegmentedControl v-model="currency" :options="currencies" :label="$t('setup.currency')" stretch />
      </div>
      <div class="flex flex-col gap-[7px] border-b border-line py-3" data-test="setup-summary">
        <span class="setup-title"><span class="setup-number">3</span>{{ $t('setup.summary') }}</span>
        <!-- wraps on a phone: with larger text the time box was squeezed to a sliver beside the
             choice; its basis is the width it needs, so the line breaks before it gets narrower.
             A desktop keeps one row, the box taking what's left. -->
        <div class="flex items-center gap-2.5 max-md:flex-wrap">
          <SegmentedControl v-model="summary" :options="summaryStates" :label="$t('setup.summary')" />
          <template v-if="hasSummaryTime">
            <label for="setup-time" class="text-[13px] font-semibold text-muted">{{ $t('setup.summaryTime') }}</label>
            <input
              id="setup-time"
              v-model="at"
              type="time"
              class="h-[42px] min-w-0 flex-1 rounded-xl border border-line bg-page px-2.5 text-[15px] max-md:basis-28"
              data-test="setup-time"
            />
          </template>
        </div>
      </div>
      <div class="flex flex-col gap-[7px] pt-3" data-test="setup-zone">
        <span class="setup-title"><span class="setup-number">4</span>{{ $t('setup.timeZone') }}</span>
        <SegmentedControl v-model="zone" :options="zones" :label="$t('setup.timeZone')" stretch />
      </div>
    </div>
    <ProblemNote v-if="problem" :text="problem" />
    <div class="button-row">
      <button class="btn btn-primary flex-[1.5]" :disabled="isSaving" data-test="setup-save" @click="save">
        <BusyLabel :busy="isSaving" :label="$t('setup.save')" :busy-label="$t('setup.saving')" />
        <ArrowRight v-if="!isSaving" class="size-[18px]" aria-hidden="true" />
      </button>
      <button class="btn btn-quiet flex-1" :disabled="isSaving" data-test="setup-later" @click="skip">
        {{ $t('setup.later') }}
      </button>
    </div>
  </WelcomeLayout>
</template>

<style scoped>
/* Each choice's numbered title (board Setup). */
.setup-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 700;
}
.setup-number {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--sunk);
  color: var(--brand-ink);
  font-size: 11px;
}
</style>
