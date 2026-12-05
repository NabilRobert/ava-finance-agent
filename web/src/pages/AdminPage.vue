<script setup lang="ts">
// The admin console (D23): everyone and everything waiting for approval. Only
// the admin's Telegram account can open it; the server checks that, not this page.
import { computed, onMounted, ref } from 'vue'
import { getJson, postJson } from '@/lib/api'
import type { Approvals } from '@/lib/types'
import ApprovalList, { type Waiting } from '@/components/ApprovalList.vue'

const emit = defineEmits<{ decided: [] }>()
const waiting = ref<Approvals | null>(null)

const people = computed<Waiting[]>(() =>
  (waiting.value?.users ?? []).map((u) => ({
    key: u.user_id,
    label: u.display_name,
    detail: u.username ? `@${u.username}` : undefined,
    path: `users/${u.user_id}`,
  })),
)
const businesses = computed<Waiting[]>(() =>
  (waiting.value?.businesses ?? []).map((b) => ({
    key: b.business_id,
    label: b.name,
    path: `businesses/${b.business_id}`,
  })),
)
const members = computed<Waiting[]>(() =>
  (waiting.value?.members ?? []).map((m) => ({
    key: `${m.business_id}/${m.user_id}`,
    label: m.display_name,
    detail: `→ ${m.business_name}`,
    path: `members/${m.business_id}/${m.user_id}`,
  })),
)

async function load(): Promise<void> {
  waiting.value = await getJson<Approvals>('/api/admin/approvals')
}

async function decide(path: string, approve: boolean): Promise<void> {
  await postJson(`/api/admin/approvals/${path}`, { approve })
  await load()
  emit('decided')
}

onMounted(load)
</script>

<template>
  <div v-if="waiting" class="grid gap-5 lg:grid-cols-3">
    <ApprovalList title="New people" :items="people" empty-text="Nobody is waiting." @decide="decide" />
    <ApprovalList title="New businesses" :items="businesses" empty-text="No businesses are waiting." @decide="decide" />
    <ApprovalList title="Members joining" :items="members" empty-text="Nobody is joining." @decide="decide" />
  </div>
</template>
