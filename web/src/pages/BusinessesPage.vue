<script setup lang="ts">
// Businesses (D23): make one (it waits for the admin), and share its invite link.
import { onMounted, ref } from 'vue'
import { Link } from 'lucide-vue-next'
import { failureMessage, postJson } from '@/lib/api'
import { loadBusinesses, session } from '@/lib/session'
import BaseCard from '@/components/BaseCard.vue'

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
    note.value = failureMessage(error, "Couldn't make it")
  }
}

async function invite(businessId: string): Promise<void> {
  const answer = await postJson<{ link: string }>(`/api/businesses/${businessId}/invites`)
  links.value = { ...links.value, [businessId]: answer.link }
}

onMounted(loadBusinesses)
</script>

<template>
  <div class="mx-auto max-w-2xl space-y-4">
    <BaseCard title="Make a business">
      <form class="flex gap-2" @submit.prevent="create">
        <input v-model="name" class="field flex-1" placeholder="Business name" aria-label="Business name" required />
        <button class="btn btn-primary">Make it</button>
      </form>
      <p v-if="note" class="mt-3">{{ note }}</p>
    </BaseCard>
    <BaseCard title="Your businesses">
      <ul class="divide-y divide-line">
        <li v-for="b in session.businesses" :key="b.business_id" class="space-y-2 py-3">
          <div class="flex items-center justify-between gap-2">
            <span
              >{{ b.name }} <span class="text-sm text-muted">· {{ b.role }}</span></span
            >
            <span v-if="b.business_status !== 'approved'" class="text-sm text-plum">waiting for approval</span>
            <span v-else-if="b.membership_status !== 'approved'" class="text-sm text-plum">join pending</span>
            <button v-else-if="b.role === 'owner'" class="btn btn-quiet" @click="invite(b.business_id)">
              <Link class="size-4" /> Invite link
            </button>
          </div>
          <p v-if="links[b.business_id]" class="rounded-2xl bg-page p-3 text-sm break-all">
            Share this; it opens Ava on Telegram and lasts 7 days:
            <code data-test="invite-link">{{ links[b.business_id] }}</code>
          </p>
        </li>
        <li v-if="!session.businesses.length" class="py-3 text-muted">No businesses yet.</li>
      </ul>
    </BaseCard>
  </div>
</template>
