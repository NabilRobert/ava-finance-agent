<script setup lang="ts">
// The frame around every page: on a desktop the sidebar; on a phone the wordmark, the
// language and the view at the top, and the bottom bar. Each page gets the day's date
// and its title; Home greets instead.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { greetingKey, longDate } from '@/lib/dates'
import { BOTTOM_BAR, MORE, SIDEBAR, pagesFor, type Viewer } from '@/lib/pages'
import type { Lang } from '@/lib/preferences'
import AvaWordmark from '@/components/AvaWordmark.vue'
import BottomNav from './BottomNav.vue'
import LangSwitch from './LangSwitch.vue'
import ScopeSwitch from './ScopeSwitch.vue'
import SideNav from './SideNav.vue'

const TITLE_KEYS: Record<string, string> = { admin: 'admin.title' }

const props = defineProps<{ viewer: Viewer }>()
const route = useRoute()
const { t, locale } = useI18n()

const sidebarPages = computed(() => pagesFor(props.viewer, SIDEBAR))
// A waiting admin has no everyday pages: their bar shows what they may open instead.
const barPages = computed(() =>
  props.viewer.isApproved ? pagesFor(props.viewer, BOTTOM_BAR) : pagesFor(props.viewer, MORE),
)
const today = computed(() => longDate(locale.value as Lang))
const title = computed(() => {
  const name = String(route.name ?? '')
  if (name === 'home') return t(`home.greeting.${greetingKey()}`)
  return t(TITLE_KEYS[name] ?? String(route.meta.label ?? 'nav.home'))
})
</script>

<template>
  <div class="flex min-h-dvh">
    <SideNav :pages="sidebarPages" :show-scope="viewer.isApproved" />
    <div class="flex min-w-0 flex-1 flex-col">
      <div class="flex items-center gap-2 px-5 pt-4 md:hidden">
        <RouterLink to="/" class="text-brand-ink no-underline"><AvaWordmark size="md" /></RouterLink>
        <span class="ml-auto"><LangSwitch /></span>
        <ScopeSwitch v-if="viewer.isApproved" compact class="w-40" />
      </div>
      <header class="flex flex-col gap-1 px-5 pt-4 pb-2 md:px-11 md:pt-8">
        <span class="text-[15px] text-muted">{{ today }}</span>
        <h1 class="m-0 text-[32px] leading-tight font-semibold tracking-[-0.015em] md:text-[42px]">{{ title }}</h1>
      </header>
      <main class="w-full max-w-[1100px] flex-1 px-5 pt-3 pb-32 md:px-11 md:pb-10">
        <slot />
      </main>
    </div>
    <BottomNav :pages="barPages" />
  </div>
</template>
