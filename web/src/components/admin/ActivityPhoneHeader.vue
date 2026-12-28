<script setup lang="ts">
// The phone header of Proses Yosan and its Logs page (board Activity): on the brand colour,
// a back button, the title with what the page holds, the Logs link where asked for, the bell
// while it's on (D142), and a search button that opens the request lookup. The caller gives the words and where back
// goes (a page's name in lib/pages.ts), so each page says its own.
import { ArrowLeft, History, Search } from 'lucide-vue-next'
import PageBell from '@/components/bell/PageBell.vue'

defineProps<{
  title: string
  note: string
  backTo: string // the page back goes to, by name
  backLabel: string
  hasLogsLink?: boolean // Proses Yosan's link to the Logs page (D101)
}>()
const isLookupOpen = defineModel<boolean>('lookupOpen', { required: true })
</script>

<template>
  <header
    class="-mx-5 -mt-4 flex items-center gap-3 rounded-b-[28px] bg-pattern-brand px-5 pt-3.5 pb-4 text-on-brand md:hidden"
  >
    <RouterLink
      :to="{ name: backTo }"
      class="grid size-10 shrink-0 place-items-center rounded-full bg-on-brand/12 text-on-brand no-underline"
      :aria-label="backLabel"
      data-test="phone-back"
    >
      <ArrowLeft class="size-5" aria-hidden="true" />
    </RouterLink>
    <span class="flex min-w-0 flex-1 flex-col">
      <span class="font-display text-[28px] leading-[1.2]">{{ title }}</span>
      <span class="text-[13px] text-on-brand-muted">{{ note }}</span>
    </span>
    <RouterLink
      v-if="hasLogsLink"
      :to="{ name: 'logs' }"
      class="grid size-10 shrink-0 place-items-center rounded-full bg-on-brand/12 text-on-brand no-underline"
      :aria-label="$t('activity.logs.open')"
      data-test="logs-link"
    >
      <History class="size-[19px]" aria-hidden="true" />
    </RouterLink>
    <PageBell on-brand />
    <button
      type="button"
      class="grid size-10 shrink-0 place-items-center rounded-full bg-on-brand/12"
      :aria-label="$t('activity.lookup.label')"
      :aria-expanded="isLookupOpen"
      data-test="lookup-open"
      @click="isLookupOpen = !isLookupOpen"
    >
      <Search class="size-[19px]" aria-hidden="true" />
    </button>
  </header>
</template>
