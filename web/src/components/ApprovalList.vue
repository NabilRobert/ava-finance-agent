<script setup lang="ts">
// The things of one kind waiting for the admin (people, businesses or members), each
// with Approve and Decline.
import { Check } from 'lucide-vue-next'

export interface Waiting {
  key: string
  label: string
  detail: string // "@username · 5 Des"
  path: string // under /api/admin/approvals/
}

defineProps<{ items: Waiting[] }>()
const emit = defineEmits<{ decide: [path: string, approve: boolean] }>()

const initials = (label: string): string =>
  label
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('')
</script>

<template>
  <ul class="m-0 list-none overflow-hidden rounded-xs border border-line bg-card p-0">
    <li
      v-for="(item, index) in items"
      :key="item.key"
      class="grid grid-cols-[40px_minmax(0,1fr)] items-center gap-3.5 px-4 py-3 sm:grid-cols-[40px_minmax(0,1fr)_auto]"
      :class="index ? 'border-t border-line' : ''"
    >
      <span class="grid size-10 place-items-center rounded-full bg-sunk text-[15px] font-semibold text-muted">{{
        initials(item.label)
      }}</span>
      <span class="flex min-w-0 flex-col">
        <span class="truncate text-[17px]">{{ item.label }}</span>
        <span class="truncate text-sm text-muted">{{ item.detail }}</span>
      </span>
      <span class="flex gap-2 max-sm:col-span-2">
        <button class="btn btn-primary h-10 max-sm:flex-1" @click="emit('decide', item.path, true)">
          <Check class="size-4" aria-hidden="true" />{{ $t('admin.approve') }}
        </button>
        <button class="btn btn-quiet h-10 max-sm:flex-1" @click="emit('decide', item.path, false)">
          {{ $t('admin.decline') }}
        </button>
      </span>
    </li>
    <li v-if="!items.length" class="px-4 py-5 text-muted">{{ $t('admin.nobody') }}</li>
  </ul>
</template>
