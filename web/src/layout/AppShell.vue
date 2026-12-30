<script setup lang="ts">
// The frame around every page: on a desktop the sidebar; on a phone the bottom bar, and
// each page's title with whose entries it shows (the scope pill) beside it. Each page gets
// the day's date (desktop) and its title; Home greets instead. On a phone, a page reached
// from More starts with a round back button to it (boards Wawasan, Businesses, Activity…).
// A page may put a kicker over its desktop title in place of the date, and a link to a
// related page at the header's right (board DesktopAdmin), or its own buttons there
// (PAGE_ACTIONS, filled by the page: Assets' "Tambah"). After an update, "what's new" opens
// once (WhatsNew). The Assets item shows once assets are switched on (D58). While reports are
// on (D98), the header's flag opens "Laporkan / Usulkan" with the page's path, and the
// admin's sidebar counts the new ones beside Reports. While the account is frozen (D102), a
// banner over every page says so; Add and Ask are closed (lib/pages.ts: mayOpen). Frozen for not
// paying (D160), another banner has the days and the ways on, and Add and Ask say why they are
// closed in place of the page; Paket says it all itself, so no banner there. The header's
// bell (D142) opens the announcements, the newest release and the person's notices; on a phone,
// Home and Ask, which draw their own header, carry it there (Proses Yosan's has no room).
import { ArrowLeft, Flag } from 'lucide-vue-next'
import { computed, defineAsyncComponent, onMounted, watch, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { greetingKey, longDate } from '@/lib/dates'
import { assetsState, loadAssetsChoice } from '@/lib/assets'
import { bell, closeBell, isReleaseUnread, loadBell } from '@/lib/bell'
import {
  BOTTOM_BAR,
  MORE,
  PAGE_ACTIONS,
  SIDEBAR,
  closedWhileFrozen,
  listedFor,
  pagesFor,
  type Page,
  type Viewer,
} from '@/lib/pages'
import { loadWaitingProofs, paymentsState } from '@/lib/payments'
import { firstName } from '@/lib/person'
import { closePlanReminder, loadPlanAndReminder, ownPlan, unpaidDays } from '@/lib/ownPlan'
import NoteBox from '@/components/ui/NoteBox.vue'
import { closeReportForm, loadNewCount, openReportForm, reportsState } from '@/lib/reports'
import { session, usableBusinesses } from '@/lib/session'
import { LATEST, closeWhatsNew, openWhatsNew, showIfNew, whatsNew } from '@/lib/whatsNew'
import PageBell from '@/components/bell/PageBell.vue'
import { useTitleRow } from '@/lib/titleRow'
import BottomNav from './BottomNav.vue'
import ScopeSwitch from './ScopeSwitch.vue'
import SideNav from './SideNav.vue'

// Loaded when first shown (shown only after an update or when asked for), so the page itself loads less.
const WhatsNew = defineAsyncComponent(() => import('@/components/ui/WhatsNew.vue'))
const PlanReminderDialog = defineAsyncComponent(() => import('@/components/plan/PlanReminderDialog.vue'))
const UnpaidBanner = defineAsyncComponent(() => import('@/components/plan/UnpaidBanner.vue'))
const UnpaidClosed = defineAsyncComponent(() => import('@/components/plan/UnpaidClosed.vue'))
const ReportDialog = defineAsyncComponent(() => import('@/components/reports/ReportDialog.vue'))
const BellPanel = defineAsyncComponent(() => import('@/components/bell/BellPanel.vue'))

const TITLE_KEYS: Record<string, string> = { admin: 'admin.title' }
// The line over a desktop title: the date, or what the page belongs to ("ADMIN").
const KICKER_KEYS: Record<string, string> = {
  admin: 'nav.admin',
  activity: 'nav.admin',
  reports: 'nav.admin',
  logs: 'nav.activity',
}
// A page's link to a related page, at its desktop header's right (Admin → Proses Yosan →
// its Logs, D101, and back).
const HEADER_LINKS: Record<string, string> = { admin: 'activity', activity: 'logs', logs: 'activity' }
// Pages whose phone design has no page title (Home, Ask, Proses Yosan and its Logs draw their own).
const PHONE_UNTITLED = ['home', 'ask', 'activity', 'logs']

const props = defineProps<{ viewer: Viewer }>()
const emit = defineEmits<{ 'signed-out': [] }>()
const route = useRoute()
const { t, locale } = useI18n()

const navViewer = computed<Viewer>(() => ({ ...props.viewer, hasAssets: assetsState.choice?.is_on === true }))
const sidebarPages = computed(() => listedFor(navViewer.value, SIDEBAR))
// A waiting admin has no everyday pages: their bar shows what they may open instead.
const barPages = computed(() =>
  props.viewer.isApproved ? pagesFor(props.viewer, BOTTOM_BAR) : pagesFor(props.viewer, MORE),
)
const today = computed(() => longDate(locale.value))
const businessName = computed(() => usableBusinesses().find((b) => b.business_id === session.businessId)?.name)
// In a business's view, Home is titled with its name and Entries reads "Catatan usaha".
// "Selamat sore, Rina": the time of day, then their first name when Ava knows it (D36).
function greeting(): string {
  const timeOfDay = t(`home.greeting.${greetingKey()}`)
  const name = firstName(session.me?.display_name)
  return name ? t('home.greetingNamed', { greeting: timeOfDay, name }) : timeOfDay
}

// Only someone let in may send one: Yosan refuses the others (D98).
const canReport = computed(() => props.viewer.isApproved && props.viewer.hasReports === true)
const badges = computed(() => ({ reports: reportsState.newCount, payments: paymentsState.waitingProofs }))
// The admin's count of proofs that wait (D141), a nicety too: a failed count keeps the last.
function countWaitingProofs(): void {
  if (props.viewer.isAdmin) void loadWaitingProofs().catch(() => undefined)
}

// Ava answers the bell for anyone let in, plans on or off (src/ava/api/bell.py).
const hasBell = computed(() => props.viewer.isApproved)
const isReleaseNew = computed(() => isReleaseUnread())
watchEffect(() => {
  bell.isOn = hasBell.value
})
// Each page change looks again, so a notice from a payment or reminder shows without a reload.
watch(
  () => route.fullPath,
  () => {
    if (hasBell.value) void loadBell()
    countWaitingProofs()
  },
)

function openReleaseFromBell(): void {
  closeBell()
  openWhatsNew()
}

onMounted(() => {
  showIfNew()
  if (props.viewer.isApproved) void loadAssetsChoice()
  if (hasBell.value) void loadBell()
  // A plan's reminder pops up once plans are on (D138), after "Yang baru" if both wait; a
  // failed read shows none, and the bell and chats still tell it.
  if (hasBell.value) void loadPlanAndReminder().catch(() => undefined)
  // The badge is a nicety: a failed count leaves it hidden, and Reports itself says why.
  if (props.viewer.isAdmin && props.viewer.hasReports) void loadNewCount().catch(() => undefined)
  countWaitingProofs()
})

const isUnderMore = computed(() => MORE.includes(String(route.name)))
// Pages about the person, not about whose entries are shown, carry no scope pill (board Account).
// Assets and the Sheet are a person's own holdings only (D51); Reports is everyone's (D98);
// a plan is the person's own (D135), and Pembayaran and Pengumuman everyone's (D136, D142).
const UNSCOPED_PAGES = ['account', 'about', 'assets', 'sheet', 'reports', 'plan', 'payments', 'announcements']
const showsScope = computed(() => props.viewer.isApproved && !UNSCOPED_PAGES.includes(String(route.name)))
const routeName = computed(() => String(route.name ?? ''))
const unpaid = computed(() => unpaidDays(ownPlan.today))
const closedPage = computed(() => (unpaid.value ? closedWhileFrozen(routeName.value) : undefined))
const kicker = computed(() => KICKER_KEYS[routeName.value])
const headerLink = computed<Page | undefined>(() => {
  const target = HEADER_LINKS[routeName.value]
  return target ? pagesFor(props.viewer, [target])[0] : undefined
})
const title = computed(() => {
  const name = String(route.name ?? '')
  if (name === 'home') return businessName.value ?? greeting()
  if (name === 'entries' && businessName.value) return t('nav.businessEntries')
  return t(TITLE_KEYS[name] ?? String(route.meta.label ?? 'nav.home'))
})
// On a phone, a title too long to sit beside the buttons takes a row of its own under them.
const { isOwnRow: isTitleOnItsOwnRow } = useTitleRow(title)
</script>

<template>
  <div class="flex min-h-dvh">
    <SideNav :pages="sidebarPages" :show-scope="viewer.isApproved" :badges="badges" @signed-out="emit('signed-out')" />
    <div class="flex min-w-0 flex-1 flex-col">
      <!-- On a phone the design drops the date line; Home and Ask have no page title. -->
      <header
        ref="titleRow"
        class="mx-auto flex w-full max-w-[1196px] items-center gap-3 px-page-side pt-5 max-md:flex-wrap md:items-end md:gap-4 md:px-12 md:pt-10"
        :class="[
          PHONE_UNTITLED.includes(String(route.name)) ? 'max-md:sr-only' : '',
          { 'justify-end': isTitleOnItsOwnRow },
        ]"
        :data-title-row="isTitleOnItsOwnRow ? 'own' : 'beside'"
      >
        <RouterLink
          v-if="isUnderMore"
          to="/more"
          class="grid size-11 shrink-0 place-items-center rounded-full bg-card text-ink no-underline shadow-[0_2px_8px_rgb(0_0_0/0.08)] md:hidden"
          :class="{ 'me-auto': isTitleOnItsOwnRow }"
          :aria-label="$t('shell.backToMore')"
          data-test="back-to-more"
        >
          <ArrowLeft class="size-5" aria-hidden="true" />
        </RouterLink>
        <!-- The title keeps a label's room on a phone; with larger text the pill and the flag
             wrap under it instead of squeezing it to nothing. When the whole title doesn't fit
             beside the buttons, it goes last, on a row of its own (lib/titleRow.ts). -->
        <div
          data-title-box
          class="flex min-w-label flex-1 flex-col md:min-w-0 md:gap-1"
          :class="{ 'order-last basis-full': isTitleOnItsOwnRow }"
        >
          <span v-if="kicker" class="kicker max-md:hidden">{{ $t(kicker) }}</span>
          <span v-else class="text-[15px] text-muted max-md:hidden">{{ today }}</span>
          <!-- Beside the buttons it is cut short if need be; on its own row it wraps instead. -->
          <h1
            ref="pageTitle"
            class="m-0 text-[28px] leading-tight md:text-[34px]"
            :class="isTitleOnItsOwnRow ? 'text-balance' : 'max-md:truncate'"
          >
            {{ title }}
          </h1>
        </div>
        <ScopeSwitch v-if="showsScope" look="header" class="min-w-0 md:hidden" />
        <div :id="PAGE_ACTIONS" class="flex shrink-0 items-center gap-2 empty:hidden" />
        <PageBell :class="PHONE_UNTITLED.includes(routeName) ? 'max-md:hidden' : ''" />
        <button
          v-if="canReport"
          type="button"
          class="grid size-11 shrink-0 place-items-center rounded-full bg-card text-ink shadow-[0_2px_8px_rgb(0_0_0/0.08)]"
          :aria-label="$t('reports.open')"
          :title="$t('reports.open')"
          data-test="open-report"
          @click="openReportForm"
        >
          <Flag class="size-5" aria-hidden="true" />
        </button>
        <RouterLink
          v-if="headerLink"
          :to="headerLink.path"
          class="btn btn-quiet h-11 shrink-0 rounded-[14px] px-[18px] text-[15px] no-underline max-md:hidden"
          data-test="header-link"
        >
          <component :is="headerLink.icon" class="size-[18px]" aria-hidden="true" />{{ $t(headerLink.label) }}
        </RouterLink>
      </header>
      <!-- On a phone the foot keeps room for the fixed bar (in rem, so it grows with the text,
           as the bar does), so the last item scrolls clear. The safe-area inset is the home
           indicator's room, but env() reports it only under viewport-fit=cover, which
           index.html doesn't set: iOS keeps the page above the indicator itself and the inset
           is 0. It stays so the foot is still right if cover is ever turned on. -->
      <main
        class="mx-auto w-full max-w-[1196px] flex-1 px-page-side pt-4 pb-[calc(8rem+env(safe-area-inset-bottom))] md:px-12 md:pt-6 md:pb-10"
        :data-push="isUnderMore ? '' : undefined"
      >
        <NoteBox
          v-if="viewer.isFrozen"
          kind="clock"
          :text="$t('shell.frozen')"
          class="mb-4"
          data-test="frozen-banner"
        />
        <UnpaidBanner v-if="unpaid && routeName !== 'plan'" :days="unpaid" />
        <UnpaidClosed v-if="closedPage" :page="closedPage" />
        <slot v-else />
      </main>
    </div>
    <BottomNav :pages="barPages" />
    <WhatsNew v-if="whatsNew.isOpen" :release="LATEST" @close="closeWhatsNew" />
    <PlanReminderDialog v-else-if="ownPlan.reminder" :reminder="ownPlan.reminder" @close="closePlanReminder" />
    <BellPanel
      v-if="bell.isOpen"
      :notices="bell.notices"
      :announcements="bell.announcements"
      :release="LATEST"
      :is-release-unread="isReleaseNew"
      :has-failed="bell.hasFailed"
      @close="closeBell"
      @open-release="openReleaseFromBell"
    />
    <ReportDialog v-if="reportsState.isFormOpen" :page="route.path" @close="closeReportForm" />
  </div>
</template>
