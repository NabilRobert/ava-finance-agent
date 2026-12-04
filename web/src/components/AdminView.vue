<script setup lang="ts">
// The admin console (D23): everyone and everything waiting for approval. Only
// the admin's Telegram account can open it; the server checks that, not this page.
import { onMounted, ref } from 'vue'
import { getJson, postJson } from '@/lib/api'
import type { Approvals } from '@/lib/types'

const emit = defineEmits<{ decided: [] }>()
const waiting = ref<Approvals | null>(null)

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
  <section v-if="waiting" class="space-y-4">
    <h2 class="text-lg font-medium">New people</h2>
    <ul class="space-y-2">
      <li v-for="u in waiting.users" :key="u.user_id" class="flex items-center justify-between rounded bg-white p-2">
        <span
          >{{ u.display_name }} <span v-if="u.username" class="text-stone-500">@{{ u.username }}</span></span
        >
        <span class="flex gap-2">
          <button class="rounded bg-emerald-600 px-2 py-1 text-white" @click="decide(`users/${u.user_id}`, true)">
            Approve
          </button>
          <button class="rounded border px-2 py-1" @click="decide(`users/${u.user_id}`, false)">Decline</button>
        </span>
      </li>
      <li v-if="!waiting.users.length" class="text-stone-500">Nobody is waiting.</li>
    </ul>
    <h2 class="text-lg font-medium">New businesses</h2>
    <ul class="space-y-2">
      <li v-for="b in waiting.businesses" :key="b.business_id" class="flex justify-between rounded bg-white p-2">
        <span>{{ b.name }}</span>
        <span class="flex gap-2">
          <button
            class="rounded bg-emerald-600 px-2 py-1 text-white"
            @click="decide(`businesses/${b.business_id}`, true)"
          >
            Approve
          </button>
          <button class="rounded border px-2 py-1" @click="decide(`businesses/${b.business_id}`, false)">
            Decline
          </button>
        </span>
      </li>
      <li v-if="!waiting.businesses.length" class="text-stone-500">No businesses are waiting.</li>
    </ul>
    <h2 class="text-lg font-medium">Members joining</h2>
    <ul class="space-y-2">
      <li
        v-for="m in waiting.members"
        :key="`${m.business_id}/${m.user_id}`"
        class="flex justify-between rounded bg-white p-2"
      >
        <span>{{ m.display_name }} → {{ m.business_name }}</span>
        <span class="flex gap-2">
          <button
            class="rounded bg-emerald-600 px-2 py-1 text-white"
            @click="decide(`members/${m.business_id}/${m.user_id}`, true)"
          >
            Approve
          </button>
          <button class="rounded border px-2 py-1" @click="decide(`members/${m.business_id}/${m.user_id}`, false)">
            Decline
          </button>
        </span>
      </li>
      <li v-if="!waiting.members.length" class="text-stone-500">Nobody is joining.</li>
    </ul>
  </section>
</template>
