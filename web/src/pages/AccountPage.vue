<script setup lang="ts">
// The person's settings: language, light or dark, and the theme for this browser, their home currency
// (D39), the daily summary (D42), signing out, and deleting everything Ava keeps about them
// (with 3 days to undo).
import type { Option } from '@/lib/options'
import { Download, LogOut } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { switchLang } from '@/i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import type { Currency } from '@/lib/money'
import { handle } from '@/lib/person'
import { applyTheme, savedTheme, type Lang, type Theme } from '@/lib/preferences'
import { session, signOut } from '@/lib/session'
import DailySummaryRow from '@/components/account/DailySummaryRow.vue'
import DeleteMyData from '@/components/account/DeleteMyData.vue'
import StyleRow from '@/components/account/StyleRow.vue'
import PersonAvatar from '@/components/PersonAvatar.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

const emit = defineEmits<{ 'signed-out': [] }>()
const { t, locale } = useI18n()
const theme = ref<Theme>(savedTheme())
const lang = computed<Lang>({ get: () => locale.value, set: switchLang })
const langs: Option<Lang>[] = [
  { value: 'id', label: 'Indonesia' },
  { value: 'en', label: 'English' },
  { value: 'ja', label: '日本語' },
]
const themes = computed(() =>
  (['device', 'light', 'dark'] as Theme[]).map((value) => ({ value, label: t(`account.themes.${value}`) })),
)
// The phone's narrower control says "Perangkat" for following the device.
const themesShort = computed(() =>
  themes.value.map((option) => (option.value === 'device' ? { ...option, label: t('account.deviceShort') } : option)),
)

const homeCurrency = computed<Currency>(() => session.me?.home_currency ?? 'IDR')
const currencies = computed(() =>
  (['IDR', 'JPY'] as Currency[]).map((value) => ({ value, label: t(`account.currencies.${value}`) })),
)
const currencyProblem = ref('')

// Only new entries follow the change; the note beside it says so (D39).
async function pickCurrency(value: Currency): Promise<void> {
  if (value === homeCurrency.value) return
  currencyProblem.value = ''
  try {
    const changed = await postJson<{ home_currency: Currency }>('/api/home-currency', { home_currency: value })
    if (session.me) session.me.home_currency = changed.home_currency
  } catch (error) {
    currencyProblem.value = failureMessage(error)
  }
}

function pickTheme(value: Theme): void {
  theme.value = value
  applyTheme(value)
}

async function leave(): Promise<void> {
  await signOut()
  emit('signed-out')
}
</script>

<template>
  <div class="grid gap-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-11">
    <div class="flex flex-col gap-5">
      <div class="flex items-center gap-3 md:gap-4" data-test="account-person">
        <PersonAvatar :name="session.me?.display_name" size="lg" />
        <span class="flex min-w-0 flex-col">
          <span class="truncate text-xl font-semibold md:text-2xl">{{
            session.me?.display_name ?? $t('nav.account')
          }}</span>
          <span class="text-[15px] text-muted md:hidden"
            >{{ handle(session.me?.username) ?? '' }}<template v-if="session.me?.username"> · </template
            >{{ $t('shell.viaTelegram') }}</span
          >
          <span v-if="session.me?.username" class="text-[15px] text-muted max-md:hidden">{{
            handle(session.me.username)
          }}</span>
          <span class="text-sm text-muted max-md:hidden">{{ $t('shell.telegram') }}</span>
        </span>
      </div>
      <div class="flex flex-col">
        <div
          class="flex flex-col gap-2.5 border-t border-line py-3.5 md:flex-row md:items-center md:gap-4"
          data-test="language-row"
        >
          <span class="flex flex-1 flex-col">
            <span class="text-[17px]">{{ $t('account.language') }}</span>
            <span class="text-sm text-muted max-md:hidden">{{ $t('account.languageNote') }}</span>
          </span>
          <SegmentedControl v-model="lang" class="md:w-auto" :options="langs" :label="$t('account.language')" stretch />
        </div>
        <div class="flex flex-col gap-2.5 border-t border-line py-3.5 md:flex-row md:items-center md:gap-4">
          <span class="flex flex-1 flex-col">
            <span class="text-[17px]">{{ $t('account.theme') }}</span>
            <span class="text-sm text-muted max-md:hidden">{{ $t('account.themeNote') }}</span>
          </span>
          <SegmentedControl
            :model-value="theme"
            class="md:hidden"
            :options="themesShort"
            :label="$t('account.theme')"
            stretch
            @update:model-value="pickTheme"
          />
          <SegmentedControl
            :model-value="theme"
            class="max-md:hidden"
            :options="themes"
            :label="$t('account.theme')"
            @update:model-value="pickTheme"
          />
        </div>
        <StyleRow />
        <div
          class="flex flex-col gap-2.5 border-t border-line py-3.5 md:flex-row md:items-center md:gap-4"
          data-test="home-currency-row"
        >
          <span class="flex flex-1 flex-col">
            <span class="text-[17px]">{{ $t('account.homeCurrency') }}</span>
            <span class="text-sm text-muted">{{ $t('account.homeCurrencyNote') }}</span>
            <span v-if="currencyProblem" class="text-sm text-neg" role="alert">{{ currencyProblem }}</span>
          </span>
          <SegmentedControl
            :model-value="homeCurrency"
            class="md:w-auto"
            :options="currencies"
            :label="$t('account.homeCurrency')"
            stretch
            @update:model-value="pickCurrency"
          />
        </div>
        <DailySummaryRow />
        <div
          class="flex flex-col gap-2.5 border-t border-line py-3.5 md:flex-row md:items-center md:gap-4"
          data-test="export-row"
        >
          <span class="flex flex-1 flex-col">
            <span class="text-[17px]">{{ $t('account.export') }}</span>
            <span class="text-sm text-muted">{{ $t('account.exportNote') }}</span>
          </span>
          <a href="/api/export" download class="btn btn-quiet h-10 no-underline max-md:h-12 max-md:w-full">
            <Download class="size-4" aria-hidden="true" />{{ $t('receipt.download') }}
          </a>
        </div>
      </div>
      <button class="btn btn-quiet max-md:h-12 max-md:w-full md:w-fit" @click="leave">
        <LogOut class="size-4" aria-hidden="true" />{{ $t('common.signOut') }}
      </button>
    </div>
    <DeleteMyData />
  </div>
</template>
