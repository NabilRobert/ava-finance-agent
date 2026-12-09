<script setup lang="ts">
// The things of one kind waiting for the admin (people, businesses or members), each
// with Approve and Decline.
import { Check } from 'lucide-vue-next'
import BusyLabel from './BusyLabel.vue'

export interface Waiting {
  key: string
  label: string
  detail: string // "@username · 5 Des"
  path: string // under /api/admin/approvals/
}

// busyPath: the item whose decision is being sent; every button waits meanwhile.
defineProps<{ items: Waiting[]; busyPath: string; emptyText: string }>()
const emit = defineEmits<{ decide: [path: string, approve: boolean] }>()

const initials = (label: string): string =>
  label
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('')
</script>

<template>
  <!-- A card on a desktop; on a phone each request is its own card (the design). -->
  <ul
    class="m-0 flex list-none flex-col p-0 max-md:gap-2.5 md:overflow-hidden md:rounded-xl md:border md:border-line md:bg-card"
  >
    <li
      v-for="(item, index) in items"
      :key="item.key"
      class="grid grid-cols-[40px_minmax(0,1fr)] items-center gap-3.5 px-4 py-3 max-md:rounded-xl max-md:border max-md:border-line max-md:bg-card md:grid-cols-[40px_minmax(0,1fr)_auto]"
      :class="index ? 'md:border-t md:border-line' : ''"
    >
      <span class="grid size-10 place-items-center rounded-full bg-sunk text-[15px] font-semibold text-brand-ink">{{
        initials(item.label)
      }}</span>
      <span class="flex min-w-0 flex-col">
        <span class="truncate text-[17px]">{{ item.label }}</span>
        <span class="truncate text-sm text-muted">{{ item.detail }}</span>
      </span>
      <span class="grid grid-cols-2 gap-2 max-md:col-span-2 md:flex">
        <button
          class="btn btn-primary h-11 md:h-10"
          :disabled="Boolean(busyPath)"
          :aria-busy="busyPath === item.path"
          @click="emit('decide', item.path, true)"
        >
          <BusyLabel :busy="busyPath === item.path" :label="$t('admin.approve')" :busy-label="$t('loading.approving')">
            <Check class="size-4" aria-hidden="true" />
          </BusyLabel>
        </button>
        <button
          class="btn btn-quiet h-11 md:h-10"
          :disabled="Boolean(busyPath)"
          @click="emit('decide', item.path, false)"
        >
          {{ $t('admin.decline') }}
        </button>
      </span>
    </li>
    <li v-if="!items.length" class="px-4 py-5 text-muted max-md:px-0">{{ emptyText }}</li>
  </ul>
</template>
