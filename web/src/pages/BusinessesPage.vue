<script setup lang="ts">
// Businesses (D23): make one (it waits for the admin), and share its invite link.
import { onMounted, ref } from 'vue'
import { ApiError, postJson } from '@/lib/api'
import { loadBusinesses, session } from '@/lib/session'

const name = ref('')
const links = ref<Record<string, string>>({})
const note = ref('')

async function create(): Promise<void> {
  try {
    await postJson('/api/businesses', { name: name.value })
    name.value = ''
    note.value = 'Made. It works once the admin approves it.'
    await loadBusinesses()
  } catch (error) {
    note.value = error instanceof ApiError ? `Couldn't make it: ${error.reason}` : "Couldn't reach Ava."
  }
}

async function invite(businessId: string): Promise<void> {
  const answer = await postJson<{ link: string }>(`/api/businesses/${businessId}/invites`)
  links.value = { ...links.value, [businessId]: answer.link }
}

onMounted(loadBusinesses)
</script>

<template>
  <section class="space-y-4">
    <form class="flex gap-2" @submit.prevent="create">
      <input
        v-model="name"
        class="flex-1 rounded border px-3 py-2"
        placeholder="Business name"
        aria-label="Business name"
        required
      />
      <button class="rounded bg-stone-900 px-4 py-2 text-white">Make a business</button>
    </form>
    <p v-if="note">{{ note }}</p>
    <ul class="divide-y divide-stone-200 rounded border border-stone-200 bg-white">
      <li v-for="b in session.businesses" :key="b.business_id" class="space-y-1 p-2">
        <div class="flex items-center justify-between">
          <span
            >{{ b.name }} <span class="text-xs text-stone-500">({{ b.role }})</span></span
          >
          <span v-if="b.business_status !== 'approved'" class="text-sm text-amber-700">waiting for approval</span>
          <span v-else-if="b.membership_status !== 'approved'" class="text-sm text-amber-700">join pending</span>
          <button
            v-else-if="b.role === 'owner'"
            class="rounded border px-2 py-1 text-sm"
            @click="invite(b.business_id)"
          >
            Invite link
          </button>
        </div>
        <p v-if="links[b.business_id]" class="text-sm break-all">
          Share this; it opens Ava on Telegram and lasts 7 days:
          <code data-test="invite-link">{{ links[b.business_id] }}</code>
        </p>
      </li>
      <li v-if="!session.businesses.length" class="p-2 text-stone-500">No businesses yet.</li>
    </ul>
  </section>
</template>
