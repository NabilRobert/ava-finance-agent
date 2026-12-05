<script setup lang="ts">
// The frame around every page: sidebar on a desktop, bottom bar on a phone, and a top
// bar with the page's name and whose entries are shown.
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { BOTTOM_BAR, PAGES, SIDEBAR_ONLY, pagesFor, type Viewer } from '@/lib/pages'
import BottomNav from './BottomNav.vue'
import BusinessSwitch from './BusinessSwitch.vue'
import SideNav from './SideNav.vue'

const props = defineProps<{ viewer: Viewer }>()
const route = useRoute()
const SIDEBAR = PAGES.map((page) => page.name).filter((name) => name !== 'more')

const sidebarPages = computed(() => pagesFor(props.viewer, SIDEBAR))
// A waiting admin has no everyday pages: their bar shows what they may open instead.
const barPages = computed(() =>
  props.viewer.isApproved ? pagesFor(props.viewer, BOTTOM_BAR) : pagesFor(props.viewer, SIDEBAR_ONLY),
)
const title = computed(() => String(route.meta.label ?? 'Ava'))
</script>

<template>
  <div class="flex min-h-dvh">
    <SideNav :pages="sidebarPages" />
    <div class="flex min-w-0 flex-1 flex-col">
      <header class="flex items-center justify-between gap-3 px-4 pt-5 pb-3 md:px-8">
        <h1 class="text-xl font-semibold md:text-2xl">{{ title }}</h1>
        <BusinessSwitch v-if="viewer.isApproved" />
      </header>
      <main class="mx-auto w-full max-w-5xl flex-1 px-4 pb-28 md:px-8 md:pb-10">
        <slot />
      </main>
    </div>
    <BottomNav :pages="barPages" />
  </div>
</template>
