<script setup lang="ts">
// Whose entries every page shows: Pribadi (the person's own) or a business. Businesses
// still waiting for approval are listed, greyed; "Buat usaha" leads to Businesses.
// Three looks from the design: the sidebar's field, a page header's pill on a phone, and a
// pill on the brand colour (Home's header on a phone).
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { BriefcaseBusiness, Check, ChevronDown, Plus, UserRound } from 'lucide-vue-next'
import { session, usableBusinesses } from '@/lib/session'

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
// Pills at a row's end open their menu leftwards; the others open from their left edge.
const isPill = computed(() => props.look === 'header' || props.look === 'onBrand')
const router = useRouter()
const isOpen = ref(false)
const waiting = computed(() => session.businesses.filter((b) => !usableBusinesses().includes(b)))
const current = computed(() => usableBusinesses().find((b) => b.business_id === session.businessId)?.name)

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
      class="flex items-center gap-1.5 whitespace-nowrap"
      :class="LOOKS[look]"
      :aria-expanded="isOpen"
      @click="isOpen = !isOpen"
    >
      <BriefcaseBusiness v-if="look === 'onBrandTitle'" class="size-4 shrink-0 text-gold" aria-hidden="true" />
      <span class="truncate">{{ current ?? $t('shell.personal') }}</span>
      <ChevronDown class="size-4 shrink-0 opacity-70" aria-hidden="true" />
    </button>
    <div v-if="isOpen" class="fixed inset-0 z-20" @click="isOpen = false" />
    <div
      v-if="isOpen"
      class="absolute top-12 z-30 flex w-64 flex-col rounded-[18px] border border-line bg-card p-1.5 text-ink shadow-(--shadow-pop)"
      :class="isPill ? 'right-0' : 'left-0'"
    >
      <button
        class="flex h-[42px] items-center gap-2.5 rounded-[12px] px-2.5 text-left hover:bg-sunk"
        :class="!session.businessId ? 'bg-sunk' : ''"
        @click="choose(null)"
      >
        <UserRound class="size-4" aria-hidden="true" />{{ $t('shell.personal') }}
        <Check v-if="!session.businessId" class="ml-auto size-4 text-brand-ink" aria-hidden="true" />
      </button>
      <button
        v-for="b in usableBusinesses()"
        :key="b.business_id"
        class="flex h-[42px] items-center gap-2.5 rounded-[12px] px-2.5 text-left hover:bg-sunk"
        :class="session.businessId === b.business_id ? 'bg-sunk' : ''"
        @click="choose(b.business_id)"
      >
        <BriefcaseBusiness class="size-4" aria-hidden="true" />{{ b.name }}
        <Check v-if="session.businessId === b.business_id" class="ml-auto size-4 text-brand-ink" aria-hidden="true" />
      </button>
      <span v-for="b in waiting" :key="b.business_id" class="flex min-h-[46px] items-center gap-2.5 px-2.5 text-muted">
        <BriefcaseBusiness class="size-4" aria-hidden="true" />
        <span class="flex flex-col leading-tight"
          >{{ b.name }}<small>{{ $t('shell.waitingApproval') }}</small></span
        >
      </span>
      <template v-if="session.me?.is_admin">
        <span class="m-1 h-px bg-line" />
        <button
          class="flex h-[42px] items-center gap-2.5 rounded-[12px] px-2.5 text-[15px] text-plum-ink hover:bg-sunk"
          @click="create"
        >
          <Plus class="size-4" aria-hidden="true" />{{ $t('shell.createBusiness') }}
        </button>
      </template>
    </div>
  </div>
</template>
