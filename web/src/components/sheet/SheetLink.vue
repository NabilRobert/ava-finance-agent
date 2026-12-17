<script setup lang="ts">
// The Aset page's way to the Google Sheet (a decision of 2026-12-17): one row, as More's,
// that opens the sheet's own page. The sheet itself lives there, so the holdings stay first.
import { ChevronRight, Sheet as SheetIcon } from 'lucide-vue-next'
</script>

<template>
  <RouterLink
    to="/sheet"
    class="card flex min-h-16 items-center gap-3.5 rounded-[22px] px-4 py-2 text-ink no-underline"
    data-test="sheet-link"
  >
    <span class="grid size-10 shrink-0 place-items-center rounded-full bg-sunk text-brand-ink">
      <SheetIcon class="size-5" aria-hidden="true" />
    </span>
    <span class="flex min-w-0 flex-1 flex-col">
      <span class="text-base font-semibold">{{ $t('sheet.title') }}</span>
      <span class="text-[13px] text-muted">{{ $t('sheet.offNote') }}</span>
    </span>
    <ChevronRight class="size-[18px] text-muted" aria-hidden="true" />
  </RouterLink>
</template>
