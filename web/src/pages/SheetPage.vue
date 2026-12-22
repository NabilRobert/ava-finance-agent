<script setup lang="ts">
// The Google Sheet's own page (A6a, D62; its own page and menu item by a decision of
// 2026-12-17, so it isn't hidden behind Account): the sheet's card, which reads /api/sheet
// itself and shows the notice, the walkthrough and the connected sheet. The page covers the
// two cases the card leaves out: assets off, where it says assets come first and leads to
// the Aset page (whose notice opens at once while they're off), and a server without a
// Google key, where it says the sheet isn't available yet.
import { computed } from 'vue'
import { sheetState } from '@/lib/sheet'
import EmptyState from '@/components/ui/EmptyState.vue'
import SheetCard from '@/components/sheet/SheetCard.vue'

const isAssetsOff = computed(() => sheetState.state?.assets_on === false)
</script>

<template>
  <div class="flex flex-col gap-4 md:gap-6">
    <EmptyState
      v-if="sheetState.isUnavailable"
      :title="$t('sheet.page.unavailableTitle')"
      data-test="sheet-unavailable"
      >{{ $t('sheet.page.unavailable') }}</EmptyState
    >
    <EmptyState v-else-if="isAssetsOff" :title="$t('sheet.page.assetsFirstTitle')" data-test="sheet-assets-first">
      {{ $t('sheet.page.assetsFirst') }}
      <template #action>
        <RouterLink to="/assets" class="dc-breathe btn btn-plum no-underline md:h-12" data-test="sheet-to-assets">
          {{ $t('sheet.page.toAssets') }}
        </RouterLink>
      </template>
    </EmptyState>
    <SheetCard />
  </div>
</template>
