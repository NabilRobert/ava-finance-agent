<script setup lang="ts">
// The frame around every page: on a desktop the sidebar; on a phone the wordmark, the
// language and the view at the top, and the bottom bar. Each page gets the day's date
// and its title; Home greets instead. After an update, "what's new" opens once (WhatsNew).
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { greetingKey, longDate } from '@/lib/dates'
import { BOTTOM_BAR, MORE, SIDEBAR, pagesFor, type Viewer } from '@/lib/pages'
import { firstName } from '@/lib/person'
import { session, usableBusinesses } from '@/lib/session'
import { LATEST, closeWhatsNew, showIfNew, whatsNew } from '@/lib/whatsNew'
import AvaWordmark from '@/components/AvaWordmark.vue'
import WhatsNew from '@/components/WhatsNew.vue'
import BottomNav from './BottomNav.vue'
import LangSwitch from './LangSwitch.vue'
import NotebookCover from './NotebookCover.vue'
import ScopeSwitch from './ScopeSwitch.vue'
import SideNav from './SideNav.vue'

const TITLE_KEYS: Record<string, string> = { admin: 'admin.title' }
// Pages whose phone design has no page title (Ask and About draw their own).
const PHONE_UNTITLED = ['home', 'ask', 'about']
// The phone's More page stands in for the sidebar, so it is solid like the sidebar: no pattern.
const SOLID_PAGES = ['more']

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
    <div class="flex min-w-0 flex-1 flex-col" :class="SOLID_PAGES.includes(String(route.name)) ? 'bg-page' : ''">
      <div class="flex items-center gap-2 px-5 pt-4 md:hidden">
        <RouterLink to="/" class="text-brand-ink no-underline"><AvaWordmark size="md" /></RouterLink>
        <span class="ml-auto"><LangSwitch /></span>
        <ScopeSwitch v-if="viewer.isApproved" compact class="max-w-44 min-w-0" />
      </div>
      <!-- On a phone the design drops the date line; Home and Ask have no page title. -->
      <header
        class="flex flex-col gap-1 px-5 pt-4 pb-2 md:px-11 md:pt-8"
        :class="PHONE_UNTITLED.includes(String(route.name)) ? 'max-md:sr-only' : ''"
      >
        <span class="text-[15px] text-muted max-md:hidden">{{ today }}</span>
        <h1 class="m-0 text-[32px] leading-tight font-semibold tracking-[-0.015em] md:text-[42px]">{{ title }}</h1>
      </header>
      <main class="w-full flex-1 px-5 pt-3 pb-32 md:px-11 md:pb-10">
        <slot />
      </main>
    </div>
    <BottomNav :pages="barPages" />
    <WhatsNew v-if="whatsNew.isOpen" :release="LATEST" @close="closeWhatsNew" />
    <NotebookCover />
  </div>
</template>
