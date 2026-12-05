<script setup lang="ts">
// What a visitor sees: sign in, a "waiting for approval" note, or Ava's tabs.
// The admin also gets the console, even while their own account waits, so they
// can approve themselves (D23).
import { computed, onMounted, ref } from 'vue'
import { session, loadMe, usableBusinesses } from '@/lib/session'
import SignIn from '@/components/SignIn.vue'
import EntriesView from '@/components/EntriesView.vue'
import AskView from '@/components/AskView.vue'
import BusinessView from '@/components/BusinessView.vue'
import AccountView from '@/components/AccountView.vue'
import AdminView from '@/components/AdminView.vue'

type Tab = 'entries' | 'ask' | 'businesses' | 'account' | 'admin'
const TAB_LABELS: Record<Tab, string> = {
  entries: 'Entries',
  ask: 'Ask',
  businesses: 'Businesses',
  account: 'Account',
  admin: 'Admin',
}

const loadFailed = ref(false)
const chosen = ref<Tab>('entries')
const isApproved = computed(() => session.me?.status === 'approved')
const tabs = computed<Tab[]>(() => {
  const own: Tab[] = isApproved.value ? ['entries', 'ask', 'businesses', 'account'] : []
  return session.me?.is_admin ? [...own, 'admin'] : own
})
const tab = computed<Tab | undefined>(() => (tabs.value.includes(chosen.value) ? chosen.value : tabs.value[0]))

async function refresh(): Promise<void> {
  try {
    await loadMe()
    loadFailed.value = false
  } catch {
    loadFailed.value = true
  }
}

onMounted(refresh)
</script>

<template>
  <main class="mx-auto max-w-3xl p-4">
    <header class="mb-4 flex flex-wrap items-center justify-between gap-2">
      <h1 class="text-2xl font-semibold">Ava</h1>
      <select
        v-if="isApproved && usableBusinesses().length"
        v-model="session.businessId"
        class="rounded border border-stone-300 bg-white px-2 py-1"
        aria-label="Whose entries"
      >
        <option :value="null">My own</option>
        <option v-for="b in usableBusinesses()" :key="b.business_id" :value="b.business_id">{{ b.name }}</option>
      </select>
    </header>

    <p v-if="loadFailed" class="text-red-700">Ava can't be reached right now. Try again in a minute.</p>
    <p v-else-if="!session.me">Loading…</p>
    <SignIn v-else-if="!session.me.signed_in" :bot-id="session.me.bot_id" @signed-in="refresh" />
    <p v-else-if="session.me.status === 'pending' && !session.me.is_admin" data-test="waiting">
      Thanks! Ava is invite-only for now. You can use it as soon as you're approved.
    </p>
    <p v-else-if="session.me.status === 'declined' && !session.me.is_admin">Ava isn't available for this account.</p>
    <template v-else>
      <nav class="mb-4 flex gap-1 border-b border-stone-300">
        <button
          v-for="name in tabs"
          :key="name"
          class="px-3 py-2"
          :class="tab === name ? 'border-b-2 border-stone-900 font-medium' : 'text-stone-500'"
          @click="chosen = name"
        >
          {{ TAB_LABELS[name] }}
        </button>
      </nav>
      <EntriesView v-if="tab === 'entries'" :business-id="session.businessId" />
      <AskView v-else-if="tab === 'ask'" :business-id="session.businessId" />
      <BusinessView v-else-if="tab === 'businesses'" />
      <AccountView v-else-if="tab === 'account'" @signed-out="refresh" />
      <AdminView v-else-if="tab === 'admin'" @decided="refresh" />
    </template>
  </main>
</template>
