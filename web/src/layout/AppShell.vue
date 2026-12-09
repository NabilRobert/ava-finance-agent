<script setup lang="ts">
// The frame around every page: on a desktop the sidebar; on a phone the bottom bar, and
// each page's title with whose entries it shows (the scope pill) beside it. Each page gets
// the day's date (desktop) and its title; Home greets instead. On a phone, a page reached
// from More starts with a round back button to it (boards Wawasan, Businesses, Activity…).
// After an update, "what's new" opens once (WhatsNew).
import { ArrowLeft } from 'lucide-vue-next'
import { computed, defineAsyncComponent, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { greetingKey, longDate } from '@/lib/dates'
import { BOTTOM_BAR, MORE, SIDEBAR, pagesFor, type Viewer } from '@/lib/pages'
import { firstName } from '@/lib/person'
import { session, usableBusinesses } from '@/lib/session'
import { LATEST, closeWhatsNew, showIfNew, whatsNew } from '@/lib/whatsNew'
import BottomNav from './BottomNav.vue'
import ScopeSwitch from './ScopeSwitch.vue'
import SideNav from './SideNav.vue'

// Loaded when first shown (shown only after an update or when asked for), so the page itself loads less.
const WhatsNew = defineAsyncComponent(() => import('@/components/WhatsNew.vue'))

const TITLE_KEYS: Record<string, string> = { admin: 'admin.title' }
// Pages whose phone design has no page title (Home and Ask draw their own).
const PHONE_UNTITLED = ['home', 'ask']

const props = defineProps<{ viewer: Viewer }>()
const emit = defineEmits<{ 'signed-out': [] }>()
const route = useRoute()
const { t, locale } = useI18n()

const sidebarPages = computed(() => pagesFor(props.viewer, SIDEBAR))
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

onMounted(showIfNew)

const isUnderMore = computed(() => MORE.includes(String(route.name)))
// Pages about the person, not about whose entries are shown, carry no scope pill (board Account).
const UNSCOPED_PAGES = ['account', 'about']
const showsScope = computed(() => props.viewer.isApproved && !UNSCOPED_PAGES.includes(String(route.name)))
const title = computed(() => {
  const name = String(route.name ?? '')
  if (name === 'home') return businessName.value ?? greeting()
  if (name === 'entries' && businessName.value) return t('nav.businessEntries')
  return t(TITLE_KEYS[name] ?? String(route.meta.label ?? 'nav.home'))
})
</script>

<template>
  <div class="flex min-h-dvh">
    <SideNav :pages="sidebarPages" :show-scope="viewer.isApproved" @signed-out="emit('signed-out')" />
    <div class="flex min-w-0 flex-1 flex-col">
      <!-- On a phone the design drops the date line; Home and Ask have no page title. -->
      <header
        class="mx-auto flex w-full max-w-[1196px] items-center gap-3 px-5 pt-5 md:flex-col md:items-start md:gap-1 md:px-12 md:pt-10"
        :class="PHONE_UNTITLED.includes(String(route.name)) ? 'max-md:sr-only' : ''"
      >
        <span class="text-[15px] text-muted max-md:hidden">{{ today }}</span>
        <RouterLink
          v-if="isUnderMore"
          to="/more"
          class="grid size-11 shrink-0 place-items-center rounded-full bg-card text-ink no-underline shadow-[0_2px_8px_rgb(0_0_0/0.08)] md:hidden"
          :aria-label="$t('shell.backToMore')"
          data-test="back-to-more"
        >
          <ArrowLeft class="size-5" aria-hidden="true" />
        </RouterLink>
        <h1 class="m-0 min-w-0 flex-1 text-[28px] leading-tight md:text-[34px]">{{ title }}</h1>
        <ScopeSwitch v-if="showsScope" look="header" class="shrink-0 md:hidden" />
      </header>
      <main
        class="mx-auto w-full max-w-[1196px] flex-1 px-5 pt-4 pb-32 md:px-12 md:pt-6 md:pb-10"
        :data-push="isUnderMore ? '' : undefined"
      >
        <slot />
      </main>
    </div>
    <BottomNav :pages="barPages" />
    <WhatsNew v-if="whatsNew.isOpen" :release="LATEST" @close="closeWhatsNew" />
  </div>
</template>
