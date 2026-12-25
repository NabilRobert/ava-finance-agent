<script setup lang="ts">
// Whose entries every page shows: Pribadi (the person's own) or a business. Businesses
// still waiting for approval are listed, greyed; "Buat usaha" leads to Businesses. The
// choices (ScopeChoices) open as the board's bottom sheet on a phone (ScopeSwitch) and as a
// menu under the button on a desktop. Three looks for the button from the design: the
// sidebar's field, a page header's pill on a phone, and a pill on the brand colour (Home's
// header on a phone). The button never grows past its box, so a long business name is cut
// short instead of widening the page.
import { computed, defineAsyncComponent, ref } from 'vue'
import { useRouter } from 'vue-router'
import { BriefcaseBusiness, ChevronDown } from 'lucide-vue-next'
import { isPhoneScreen } from '@/lib/screen'
import { session, usableBusinesses } from '@/lib/session'
import SheetHead from '@/components/ui/SheetHead.vue'
import ScopeChoices from './ScopeChoices.vue'

// Loaded when first opened as a sheet, so the page itself loads less.
const OverlayPanel = defineAsyncComponent(() => import('@/components/ui/OverlayPanel.vue'))

// onBrandTitle: a business's name as the title of Home's phone header (board BusinessHome).
type Look = 'sidebar' | 'header' | 'onBrand' | 'onBrandTitle'
const LOOKS: Record<Look, string> = {
  sidebar:
    'h-11 w-full justify-between rounded-[14px] border border-line bg-sunk px-3.5 text-[15px] font-semibold text-ink',
  header: 'h-10 rounded-[14px] border border-line bg-card px-3.5 text-sm font-semibold text-ink',
  onBrand: 'h-9 rounded-full border border-on-brand/35 bg-on-brand/10 px-3.5 text-[13px] font-semibold text-on-brand',
  onBrandTitle: 'h-[30px] max-w-full rounded-[15px] bg-on-brand/10 px-2.5 text-base font-bold text-on-brand',
}

const props = withDefaults(defineProps<{ look?: Look }>(), { look: 'sidebar' })
// Pills at a row's end open their menu leftwards; the others open from their left edge. In
// the sidebar the menu is the field's width, so the sidebar's edge never cuts it.
const isPill = computed(() => props.look === 'header' || props.look === 'onBrand')
const router = useRouter()
const isOpen = ref(false)
const isSheet = ref(false) // opened as the phone's sheet: decided when it opens
const usable = computed(() => usableBusinesses())
const waiting = computed(() => session.businesses.filter((b) => !usable.value.includes(b)))
const current = computed(() => usable.value.find((b) => b.business_id === session.businessId) ?? null)

function toggle(): void {
  isSheet.value = isPhoneScreen()
  isOpen.value = !isOpen.value
}

function choose(businessId: string | null): void {
  session.businessId = businessId
  isOpen.value = false
}

function create(): void {
  isOpen.value = false
  void router.push('/businesses')
}
</script>

<template>
  <div class="relative">
    <button
      class="flex max-w-full items-center gap-1.5 whitespace-nowrap"
      :class="LOOKS[look]"
      :aria-expanded="isOpen"
      :aria-label="`${$t('shell.showing')}: ${current?.name ?? $t('shell.personal')}`"
      data-test="scope-switch"
      @click="toggle"
    >
      <BriefcaseBusiness v-if="look === 'onBrandTitle'" class="size-4 shrink-0 text-gold" aria-hidden="true" />
      <span class="truncate">{{ current?.name ?? $t('shell.personal') }}</span>
      <ChevronDown class="size-4 shrink-0 opacity-70" aria-hidden="true" />
    </button>
    <OverlayPanel v-if="isOpen && isSheet" kind="sheet" :label="$t('shell.showing')" @close="isOpen = false">
      <div class="flex flex-col gap-1.5 px-5 pt-2.5 pb-[30px] text-ink">
        <SheetHead class="mb-1.5" :title="$t('shell.showing')" @close="isOpen = false" />
        <ScopeChoices
          :current="current?.business_id ?? null"
          :usable="usable"
          :waiting="waiting"
          :can-create="session.me?.is_admin === true"
          @choose="choose"
          @create="create"
        />
      </div>
    </OverlayPanel>
    <template v-else-if="isOpen">
      <div class="fixed inset-0 z-20" @click="isOpen = false" />
      <div
        class="absolute top-12 z-30 rounded-[22px] border border-line bg-card p-2 text-ink shadow-(--shadow-pop) animate-drop"
        :class="look === 'sidebar' ? 'inset-x-0' : isPill ? 'right-0 w-72' : 'left-0 w-72'"
        role="dialog"
        :aria-label="$t('shell.showing')"
        @keydown.esc="isOpen = false"
      >
        <ScopeChoices
          :current="current?.business_id ?? null"
          :usable="usable"
          :waiting="waiting"
          :can-create="session.me?.is_admin === true"
          @choose="choose"
          @create="create"
        />
      </div>
    </template>
  </div>
</template>
