<script setup lang="ts">
// On a phone, the pages that don't fit the bottom bar (board More): a card of rows, each with
// its round icon and a line about it (Akun shows the avatar and @handle), then What's new;
// the language in its own card; signing out below. The admin sees how many are waiting.
// While assets are off, their offer leads (board MoreAsetOff) and opens the notice; once on,
// Assets is a row with the net worth (MoreAsetOn), and switching on here says so.
import { ChevronRight, Languages, LogOut, Sparkles } from 'lucide-vue-next'
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson } from '@/lib/api'
import { assetsState, fetchWorth } from '@/lib/assets'
import { formatMoney } from '@/lib/money'
import { MORE, listedFor } from '@/lib/pages'
import { useToast } from '@/lib/toast'
import { CONNECTED_THROUGH, handle, mainChat } from '@/lib/person'
import { session, signOut } from '@/lib/session'
import { openWhatsNew } from '@/lib/whatsNew'
import type { Approvals } from '@/lib/types'
import LangSwitch from '@/layout/LangSwitch.vue'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import AssetsOffer from '@/components/assets/AssetsOffer.vue'
import StatusToast from '@/components/ui/StatusToast.vue'

// Loaded when first opened, so the page itself loads less.
const AssetsOptIn = defineAsyncComponent(() => import('@/components/assets/AssetsOptIn.vue'))

const emit = defineEmits<{ 'signed-out': [] }>()
const { t } = useI18n()
const waitingCount = ref(0) // for the admin: people, businesses and members waiting
const isAssetsOn = computed(() => assetsState.choice?.is_on === true)
const viewer = computed(() => ({
  isApproved: session.me?.status === 'approved',
  isAdmin: Boolean(session.me?.is_admin),
  hasAssets: isAssetsOn.value,
  hasReports: session.me?.reports === true,
  hasPlans: session.me?.plans === true,
}))
const pages = computed(() => listedFor(viewer.value, MORE))
const netWorth = ref('') // the Assets row's note, once on
const isReading = ref(false)
const { toast, show } = useToast()

// Pages whose row note is a fixed message.
const FIXED_NOTES: Record<string, string> = {
  add: 'more.addNote',
  insights: 'more.insightsNote',
  about: 'more.aboutNote',
  activity: 'activity.moreNote',
  reports: 'reports.moreNote',
}

function businessesNote(): string {
  const [first] = session.businesses
  const pending = session.businesses.filter(
    (b) => b.business_status !== 'approved' || b.membership_status !== 'approved',
  ).length
  if (!first) return t('businesses.none')
  return pending ? t('more.businessesNote', { name: first.name, n: pending }) : first.name
}

// The @handle, or the chat they came through; nothing for an email account with neither.
function accountNote(): string {
  const chat = mainChat(session.me)
  return handle(session.me?.username) ?? (chat ? t(CONNECTED_THROUGH[chat]) : '')
}

function noteFor(name: string): string {
  const fixed = FIXED_NOTES[name]
  if (fixed) return t(fixed)
  if (name === 'account') return accountNote()
  if (name === 'admin') return t('more.adminNote', { n: waitingCount.value })
  if (name === 'assets') return netWorth.value
  return name === 'businesses' ? businessesNote() : ''
}

async function leave(): Promise<void> {
  await signOut()
  emit('signed-out')
}

async function loadNetWorth(): Promise<void> {
  try {
    const worth = await fetchWorth()
    netWorth.value = t('assets.netWorth', { amount: formatMoney(worth.net, worth.home_currency) })
  } catch {
    netWorth.value = '' // only the note is missing; the row still opens
  }
}

function switchedOn(): void {
  isReading.value = false
  show(t('assets.more.switchedOn'), t('assets.more.switchedOnNote', { example: t('assets.empty.botExample') }))
}

watch(
  isAssetsOn,
  (isOn) => {
    if (isOn) void loadNetWorth()
  },
  { immediate: true },
)

onMounted(async () => {
  if (!viewer.value.isAdmin) return
  try {
    const waiting = await getJson<Approvals>('/api/admin/approvals')
    waitingCount.value = waiting.businesses.length
  } catch {
    waitingCount.value = 0 // only the count is missing; the Admin row still opens
  }
})
</script>

<template>
  <div class="flex flex-col gap-3.5">
    <AssetsOffer v-if="assetsState.choice?.is_on === false" @read="isReading = true" />
    <div class="card flex flex-col rounded-[22px] px-4 py-1">
      <RouterLink
        v-for="page in pages"
        :key="page.name"
        :to="page.path"
        class="flex min-h-16 items-center gap-3.5 border-b border-line text-ink no-underline"
      >
        <PersonAvatar v-if="page.name === 'account'" size="row" :name="session.me?.display_name ?? null" />
        <span v-else class="grid size-10 shrink-0 place-items-center rounded-full bg-sunk text-brand-ink">
          <component :is="page.icon" class="size-5" aria-hidden="true" />
        </span>
        <span class="flex min-w-0 flex-1 flex-col">
          <span class="text-base font-semibold">{{ $t(page.label) }}</span>
          <span v-if="noteFor(page.name)" class="truncate text-[13px] text-muted">{{ noteFor(page.name) }}</span>
        </span>
        <span
          v-if="page.name === 'admin' && waitingCount"
          class="grid h-6 min-w-6 place-items-center rounded-full bg-plum px-1.5 text-xs font-semibold text-on-accent"
          >{{ waitingCount }}</span
        >
        <ChevronRight class="size-[18px] text-muted" aria-hidden="true" />
      </RouterLink>
      <button
        type="button"
        class="flex min-h-16 items-center gap-3.5 text-left"
        data-test="open-whats-new"
        @click="openWhatsNew"
      >
        <span class="grid size-10 shrink-0 place-items-center rounded-full bg-(--cat-gold-tint) text-(--cat-gold-ink)">
          <Sparkles class="size-5" aria-hidden="true" />
        </span>
        <span class="flex-1 text-base font-semibold">{{ $t('whatsNew.open') }}</span>
        <ChevronRight class="size-[18px] text-muted" aria-hidden="true" />
      </button>
    </div>
    <!-- With larger text the switch drops under the name, at the right, rather than off screen. -->
    <div class="card flex min-h-16 flex-wrap items-center justify-end gap-x-3.5 gap-y-2 rounded-[22px] px-4 py-1">
      <span class="grid size-10 shrink-0 place-items-center rounded-full bg-sunk text-brand-ink">
        <Languages class="size-5" aria-hidden="true" />
      </span>
      <span class="flex-1 text-base font-semibold">{{ $t('shell.language') }}</span>
      <LangSwitch roomy />
    </div>
    <button
      type="button"
      class="flex min-h-14 items-center gap-3.5 rounded-[22px] border border-line px-4 text-base font-semibold text-neg"
      @click="leave"
    >
      <span class="grid size-10 shrink-0 place-items-center rounded-full bg-(--cat-red-tint)">
        <LogOut class="size-5" aria-hidden="true" />
      </span>
      {{ $t('common.signOut') }}
    </button>
    <div v-if="toast" class="fixed inset-x-5 bottom-[104px] z-20" data-test="more-toast">
      <StatusToast :text="toast.text" :note="toast.note" />
    </div>
    <AssetsOptIn v-if="isReading" @close="isReading = false" @switched="switchedOn" />
  </div>
</template>
