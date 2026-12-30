<script setup lang="ts">
// The person's settings (boards Account, DesktopAccount): who they are on a brand card, then
// one card of settings rows: their Yosan username (D144), language, light or dark, and the
// theme for this browser, their home currency (D39), the daily summary (D42), WhatsApp (D71)
// and the export; signing out, and deleting everything Yosan keeps about them (with 3 days to
// undo). Assets, an opt-in (D51), sit under the person on a phone and beside the settings on a
// wide screen (AssetsAccountSection). The Google Sheet's card is on the Aset page, beside the
// holdings it shows.
import type { Option } from '@/lib/options'
import { Download, Flag, LogOut } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { offeredLangs, switchLang } from '@/i18n'
import { postJson } from '@/lib/api'
import { emailSiteKeyOf } from '@/lib/emailSignin'
import { failureMessage } from '@/lib/failure'
import { loadDeletionFacts } from '@/lib/holdingDeletion'
import { CURRENCIES, DEFAULT_CURRENCY, type Currency } from '@/lib/money'
import { CONNECTED_THROUGH, handle, mainChat, type MainChat } from '@/lib/person'
import { canReport, openReportForm } from '@/lib/reports'
import { LANG_NAMES, applyTheme, savedTheme, type Lang, type Theme } from '@/lib/preferences'
import { session, signOut } from '@/lib/session'
import DailySummaryRow from '@/components/account/DailySummaryRow.vue'
import AssetsAccountSection from '@/components/assets/AssetsAccountSection.vue'
import CategoryManager from '@/components/categories/CategoryManager.vue'
import DeleteMyData from '@/components/account/DeleteMyData.vue'
import DeletionPending from '@/components/account/DeletionPending.vue'
import StyleRow from '@/components/account/StyleRow.vue'
import UsernameRow from '@/components/account/UsernameRow.vue'
import WhatsAppRow from '@/components/account/WhatsAppRow.vue'
import HelpContact from '@/components/ui/HelpContact.vue'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import SettingRow from '@/components/account/SettingRow.vue'
import SignInSecurity from '@/components/account/SignInSecurity.vue'

const VIA_CHAT: Record<MainChat, string> = { telegram: 'shell.viaTelegram', whatsapp: 'shell.viaWhatsApp' }
const emit = defineEmits<{ 'signed-out': [] }>()
const { t, locale } = useI18n()
const theme = ref<Theme>(savedTheme())
const lang = computed<Lang>({ get: () => locale.value, set: switchLang })
const langs = computed<Option<Lang>[]>(() => offeredLangs.value.map((value) => ({ value, label: LANG_NAMES[value] })))
const themes = computed(() =>
  (['device', 'light', 'dark'] as Theme[]).map((value) => ({ value, label: t(`account.themes.${value}`) })),
)
// The phone's narrower control says "Perangkat" for following the device.
const themesShort = computed(() =>
  themes.value.map((option) => (option.value === 'device' ? { ...option, label: t('account.deviceShort') } : option)),
)

const chat = computed(() => mainChat(session.me))
const homeCurrency = computed<Currency>(() => session.me?.home_currency ?? DEFAULT_CURRENCY)
const currencies = computed(() => CURRENCIES.map((value) => ({ value, label: t(`account.currencies.${value}`) })))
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

// The app's chain reads the name from the session, so a change here is seen there too.
function keepUsername(username: string): void {
  if (session.me) session.me.yosan_username = username
}

function pickTheme(value: Theme): void {
  theme.value = value
  applyTheme(value)
}

async function leave(): Promise<void> {
  await signOut()
  emit('signed-out')
}

// Yosan refuses every read while a whole-data deletion waits, so the assets section waits too.
onMounted(() => {
  if (!session.me?.delete_after) void loadDeletionFacts()
})
</script>

<template>
  <div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-10">
    <div class="flex flex-col gap-3.5 md:gap-4">
      <div
        class="flex items-center gap-3.5 rounded-3xl bg-pattern-brand p-[18px] text-on-brand md:gap-4 md:px-6 md:py-[22px]"
        data-test="account-person"
      >
        <PersonAvatar :name="session.me?.display_name" size="lg" class="md:size-16 md:text-[22px]" />
        <span class="flex min-w-0 flex-col gap-0.5">
          <span class="truncate text-lg font-bold md:font-display md:text-2xl md:font-normal">{{
            session.me?.display_name ?? $t('nav.account')
          }}</span>
          <span class="text-[13px] text-on-brand-muted md:hidden"
            >{{ handle(session.me?.username) ?? '' }}<template v-if="session.me?.username"> · </template
            ><template v-if="chat">{{ $t(VIA_CHAT[chat]) }}</template></span
          >
          <span v-if="session.me?.username" class="text-[15px] text-on-brand-muted max-md:hidden">{{
            handle(session.me.username)
          }}</span>
          <span v-if="chat" class="text-[13px] text-gold max-md:hidden" data-test="account-chat">{{
            $t(CONNECTED_THROUGH[chat])
          }}</span>
        </span>
      </div>
      <DeletionPending v-if="session.me?.delete_after" class="md:hidden" />
      <AssetsAccountSection v-if="!session.me?.delete_after" class="lg:hidden" />
      <div class="card rounded-3xl px-4 py-1 md:px-6">
        <UsernameRow @saved="keepUsername" />
        <SettingRow :label="$t('account.language')" :note="$t('account.languageNote')" data-test="language-row">
          <SegmentedControl v-model="lang" :options="langs" :label="$t('account.language')" dense />
        </SettingRow>
        <SettingRow :label="$t('account.theme')" :note="$t('account.themeNote')">
          <SegmentedControl
            :model-value="theme"
            class="md:hidden"
            :options="themesShort"
            :label="$t('account.theme')"
            dense
            @update:model-value="pickTheme"
          />
          <SegmentedControl
            :model-value="theme"
            class="max-md:hidden"
            :options="themes"
            :label="$t('account.theme')"
            dense
            @update:model-value="pickTheme"
          />
        </SettingRow>
        <StyleRow />
        <SettingRow
          :label="$t('account.homeCurrency')"
          :note="$t('account.homeCurrencyNote')"
          phone-note
          data-test="home-currency-row"
        >
          <SegmentedControl
            :model-value="homeCurrency"
            :options="currencies"
            :label="$t('account.homeCurrency')"
            dense
            @update:model-value="pickCurrency"
          />
          <template #below>
            <span v-if="currencyProblem" class="text-sm text-neg" role="alert">{{ currencyProblem }}</span>
          </template>
        </SettingRow>
        <DailySummaryRow :is-on-whatsapp="chat === 'whatsapp'" />
        <WhatsAppRow />
        <SettingRow :label="$t('account.export')" data-test="export-row">
          <template #aside>
            <span class="text-[12.5px] leading-[1.45] text-muted md:text-[13px]">{{ $t('account.exportNote') }}</span>
          </template>
          <a
            href="/api/export"
            download
            class="flex h-10 shrink-0 items-center gap-1.5 rounded-[14px] border border-line bg-card px-3.5 text-[13px] font-bold text-ink no-underline"
          >
            <Download class="size-4" aria-hidden="true" />{{ $t('receipt.download') }}
          </a>
        </SettingRow>
        <!-- The header's flag opens the same form; this row is how a phone finds it (D98). -->
        <SettingRow
          v-if="canReport(session.me)"
          :label="$t('reports.open')"
          :note="$t('reports.rowNote')"
          phone-note
          data-test="report-row"
        >
          <button
            type="button"
            class="flex h-10 shrink-0 items-center gap-1.5 rounded-[14px] border border-line bg-card px-3.5 text-[13px] font-bold text-ink"
            @click="openReportForm"
          >
            <Flag class="size-4" aria-hidden="true" />{{ $t('reports.send') }}
          </button>
        </SettingRow>
        <HelpContact class="py-3 md:py-4" :email="session.me?.support_email" :names-lapor="canReport(session.me)" />
      </div>
      <SignInSecurity
        v-if="!session.me?.delete_after"
        :site-key="emailSiteKeyOf(session.me)"
        @signed-out="emit('signed-out')"
      />
      <CategoryManager :business-id="session.businessId" />
      <!-- A phone signs out from More (board More); Account's board has it only on a desktop. -->
      <button type="button" class="btn btn-quiet h-11 w-fit rounded-[14px] max-md:hidden" @click="leave">
        <LogOut class="size-4" aria-hidden="true" />{{ $t('common.signOut') }}
      </button>
    </div>
    <div class="flex flex-col gap-6">
      <AssetsAccountSection v-if="!session.me?.delete_after" class="max-lg:hidden" />
      <DeleteMyData />
    </div>
  </div>
</template>
