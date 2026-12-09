<script setup lang="ts">
// The scope picker's choices (board ScopeSwitch), the same in the phone's sheet and the
// desktop's menu: Pribadi on the blue tint, then each business the person can use (its role's
// icon and tint, the current one on the sunk colour with a check), businesses still waiting
// greyed with a dashed clock, and for the admin "Buat usaha" in the accent colour.
import { Check, ChevronRight, Clock, Plus, UserRound } from 'lucide-vue-next'
import { businessLook } from '@/lib/businessLook'
import type { Business } from '@/lib/types'

defineProps<{
  current: string | null // the business shown, null for Pribadi
  usable: Business[]
  waiting: Business[]
  canCreate: boolean
}>()
const emit = defineEmits<{ choose: [businessId: string | null]; create: [] }>()
</script>

<template>
  <div class="flex flex-col gap-1">
    <button
      class="flex h-[52px] items-center gap-3 rounded-[18px] px-3 text-left text-base"
      :class="current === null ? 'bg-sunk font-bold' : 'font-semibold hover:bg-sunk'"
      :aria-current="current === null || undefined"
      data-test="scope-personal"
      @click="emit('choose', null)"
    >
      <span class="grid size-9 shrink-0 place-items-center rounded-full bg-(--cat-blue-tint) text-(--cat-blue-ink)">
        <UserRound class="size-[18px]" aria-hidden="true" />
      </span>
      <span class="flex-1">{{ $t('shell.personal') }}</span>
      <span v-if="current === null" class="grid size-7 place-items-center rounded-full bg-brand text-on-brand">
        <Check class="size-4" aria-hidden="true" />
      </span>
    </button>
    <button
      v-for="business in usable"
      :key="business.business_id"
      class="flex h-[52px] items-center gap-3 rounded-[18px] px-3 text-left text-base"
      :class="current === business.business_id ? 'bg-sunk font-bold' : 'font-semibold hover:bg-sunk'"
      :aria-current="current === business.business_id || undefined"
      :data-test="`scope-${business.business_id}`"
      @click="emit('choose', business.business_id)"
    >
      <span class="grid size-9 shrink-0 place-items-center rounded-full" :class="businessLook(business.role).swatch">
        <component :is="businessLook(business.role).icon" class="size-[18px]" aria-hidden="true" />
      </span>
      <span class="min-w-0 flex-1 truncate">{{ business.name }}</span>
      <span
        v-if="current === business.business_id"
        class="grid size-7 shrink-0 place-items-center rounded-full bg-brand text-on-brand"
      >
        <Check class="size-4" aria-hidden="true" />
      </span>
    </button>
    <div
      v-for="business in waiting"
      :key="business.business_id"
      class="flex h-[54px] items-center gap-3 px-3 text-muted"
      aria-disabled="true"
    >
      <span class="grid size-9 shrink-0 place-items-center rounded-full border-[1.5px] border-dashed border-(--other)">
        <Clock class="size-[18px]" aria-hidden="true" />
      </span>
      <span class="flex min-w-0 flex-col leading-tight">
        <span class="truncate text-base font-semibold">{{ business.name }}</span>
        <span class="text-[13px]">{{ $t('shell.waitingApproval') }}</span>
      </span>
    </div>
    <template v-if="canCreate">
      <span class="my-1.5 h-px bg-line" aria-hidden="true" />
      <button
        class="flex h-[52px] items-center gap-3 rounded-[18px] px-3 text-left text-base font-bold text-plum-ink hover:bg-sunk"
        data-test="scope-create"
        @click="emit('create')"
      >
        <span class="grid size-9 shrink-0 place-items-center rounded-full bg-(--cat-red-tint)">
          <Plus class="size-[18px]" aria-hidden="true" />
        </span>
        <span class="flex-1">{{ $t('shell.createBusiness') }}</span>
        <ChevronRight class="size-[18px]" aria-hidden="true" />
      </button>
    </template>
  </div>
</template>
