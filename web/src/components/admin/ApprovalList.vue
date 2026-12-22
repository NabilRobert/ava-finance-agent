<script setup lang="ts">
// The things of one kind waiting for the admin (people, businesses or members), each with
// Setujui and Tolak (boards AdminPhone, DesktopAdmin, AdminError, AdminEmpty). On a phone
// each request is its own card; on a desktop they're rows in one card, under the `head`
// slot (the kind switch and "approve all"). A decision Ava couldn't take keeps its row with
// a red edge and why, and Setujui turns into a breathing "Coba lagi". Nothing waiting shows
// Yosan's badge with the empty line.
import { Check, RotateCw } from 'lucide-vue-next'
import BusyLabel from '../ui/BusyLabel.vue'
import ProblemNote from '../ui/ProblemNote.vue'
import YosanMascot from '../brand/YosanMascot.vue'

export interface Waiting {
  key: string
  label: string
  detail: string // "@username · daftar 2 jam lalu"
  path: string // under /api/admin/approvals/
}

export interface FailedDecision {
  path: string
  approve: boolean
  message: string
}

// The avatars take these tints in turn, as on the boards.
const TINTS = ['blue', 'teal', 'gold'] as const

// busyPath: the item whose decision is being sent; every button waits meanwhile.
defineProps<{ items: Waiting[]; busyPath: string; emptyText: string; failed?: FailedDecision | null }>()
const emit = defineEmits<{ decide: [path: string, approve: boolean] }>()

const initials = (label: string): string =>
  label
    .replace(/^@/, '')
    .split(/[\s_]+/)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('')
const tintOf = (index: number): string => TINTS[index % TINTS.length]!
</script>

<template>
  <div class="flex flex-col gap-2.5 md:card md:gap-0 md:overflow-hidden md:rounded-[22px]">
    <div
      class="flex flex-col items-start gap-2.5 md:flex-row md:items-center md:gap-3 md:border-b md:border-line md:px-4 md:py-3.5"
    >
      <slot name="head" />
    </div>
    <ul v-if="items.length" class="m-0 flex list-none flex-col gap-2 p-0 md:gap-0">
      <li
        v-for="(item, index) in items"
        :key="item.key"
        class="flex flex-col gap-2.5 rounded-[20px] border border-line bg-card px-3.5 py-3 md:flex-row md:flex-wrap md:items-center md:gap-3.5 md:rounded-none md:border-0 md:border-t md:px-4 md:py-3.5 md:first:border-t-0"
        :class="
          failed?.path === item.path
            ? 'yb-in border-[1.5px] border-l-[6px] border-(--cat-red-ink)! md:border-t-[1.5px]'
            : ''
        "
        :data-test="failed?.path === item.path ? 'approval-failed' : 'approval'"
      >
        <span class="flex min-w-0 flex-1 items-center gap-3 md:gap-3.5">
          <span
            class="grid size-10 shrink-0 place-items-center rounded-full text-sm font-bold md:size-11"
            :style="{ background: `var(--cat-${tintOf(index)}-tint)`, color: `var(--cat-${tintOf(index)}-ink)` }"
            aria-hidden="true"
            >{{ initials(item.label) }}</span
          >
          <span class="flex min-w-0 flex-col">
            <span class="truncate text-base font-semibold md:text-[15px]">{{ item.label }}</span>
            <span class="truncate text-[13px] text-muted">{{ item.detail }}</span>
          </span>
        </span>
        <ProblemNote v-if="failed?.path === item.path" class="md:hidden" :text="failed.message" />
        <span class="grid grid-cols-2 gap-2 md:flex">
          <button
            class="btn btn-sm btn-primary h-[42px] shadow-[0_3px_0_var(--color-ledge-brand)] md:h-10"
            :class="failed?.path === item.path ? 'yb-breathe' : ''"
            :disabled="Boolean(busyPath)"
            :aria-busy="busyPath === item.path"
            data-test="approve"
            @click="emit('decide', item.path, failed?.path === item.path ? failed.approve : true)"
          >
            <BusyLabel
              :busy="busyPath === item.path"
              :label="failed?.path === item.path ? $t('common.retry') : $t('admin.approve')"
              :busy-label="$t('loading.approving')"
            >
              <RotateCw v-if="failed?.path === item.path" class="size-4" aria-hidden="true" />
              <Check v-else class="size-4" aria-hidden="true" />
            </BusyLabel>
          </button>
          <button
            class="btn btn-sm btn-quiet h-[42px] md:h-10"
            :disabled="Boolean(busyPath)"
            data-test="decline"
            @click="emit('decide', item.path, false)"
          >
            {{ $t('admin.decline') }}
          </button>
        </span>
        <ProblemNote v-if="failed?.path === item.path" class="basis-full max-md:hidden" :text="failed.message" />
      </li>
    </ul>
    <div
      v-else
      class="card flex items-center gap-7 rounded-3xl px-[18px] py-4 md:gap-10 md:rounded-none md:px-7 md:pt-7 md:pb-[30px] md:shadow-none"
      data-test="approvals-empty"
    >
      <YosanMascot class="md:hidden" :size="52" />
      <YosanMascot class="max-md:hidden" :size="72" />
      <span class="font-display text-[19px] leading-tight md:text-[22px]">{{ emptyText }}</span>
    </div>
  </div>
</template>
