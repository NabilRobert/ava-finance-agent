<script setup lang="ts">
// Proses Yosan's header on a phone (board Activity): on the brand colour, back to More, the
// title with what the page holds, and a search button that opens the request lookup.
import { ArrowLeft, Search } from 'lucide-vue-next'

const isLookupOpen = defineModel<boolean>('lookupOpen', { required: true })
</script>

<template>
  <header
    class="-mx-5 -mt-4 flex items-center gap-3 rounded-b-[28px] bg-pattern-brand px-5 pt-3.5 pb-4 text-on-brand md:hidden"
  >
    <RouterLink
      to="/more"
      class="grid size-10 shrink-0 place-items-center rounded-full bg-on-brand/12 text-on-brand no-underline"
      :aria-label="$t('shell.backToMore')"
    >
      <ArrowLeft class="size-5" aria-hidden="true" />
    </RouterLink>
    <span class="flex min-w-0 flex-1 flex-col">
      <span class="font-display text-[28px] leading-[1.2]">{{ $t('nav.activity') }}</span>
      <span class="text-[13px] text-on-brand-muted">{{ $t('admin.weekLink') }}</span>
    </span>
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
