<script setup lang="ts">
// One kind of thing waiting for the admin (people, businesses, members), each with
// Approve and Decline.
import BaseCard from './BaseCard.vue'

export interface Waiting {
  key: string
  label: string
  detail?: string
  path: string // under /api/admin/approvals/
}

defineProps<{ title: string; items: Waiting[]; emptyText: string }>()
const emit = defineEmits<{ decide: [path: string, approve: boolean] }>()
</script>

<template>
  <BaseCard :title="title">
    <ul class="divide-y divide-line">
      <li v-for="item in items" :key="item.key" class="flex flex-wrap items-center justify-between gap-2 py-3">
        <span>
          {{ item.label }} <span v-if="item.detail" class="text-muted">{{ item.detail }}</span>
        </span>
        <span class="flex gap-2">
          <button class="btn btn-primary" @click="emit('decide', item.path, true)">Approve</button>
          <button class="btn btn-quiet" @click="emit('decide', item.path, false)">Decline</button>
        </span>
      </li>
      <li v-if="!items.length" class="py-3 text-muted">{{ emptyText }}</li>
    </ul>
  </BaseCard>
</template>
