<script setup lang="ts">
// The admin console (D23), across the whole page: on the left everyone and everything
// waiting for approval, by kind, with Approve all; on the right the people already
// approved and the agreement version each accepted. Side by side on a wide screen,
// stacked on a phone. Only the admin's Telegram account can open it; the server checks
// that, not this page.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson, postJson } from '@/lib/api'
import { timeAgo } from '@/lib/dates'
import { session } from '@/lib/session'
import type { ApprovedPerson, Approvals } from '@/lib/types'
import ApprovalList, { type Waiting } from '@/components/ApprovalList.vue'
import ApprovedPeople from '@/components/admin/ApprovedPeople.vue'
import BusyLabel from '@/components/BusyLabel.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import SectionHead from '@/components/SectionHead.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

type Kind = 'people' | 'businesses' | 'members'

const emit = defineEmits<{ decided: [] }>()
const { t, locale } = useI18n()
const waiting = ref<Approvals | null>(null)
const approved = ref<{ people: ApprovedPerson[]; newest_version: number } | null>(null)
const kind = ref<Kind>('people')
const busyPath = ref('') // a decision on its way: an item's path, or 'all'

function when(requestedAt: string): string {
  const ago = timeAgo(locale.value, requestedAt)
  return ago.unit === 'date' ? ago.date : t(`admin.ago.${ago.unit}`, { n: ago.n })
}
const lists = computed<Record<Kind, Waiting[]>>(() => ({
  people: (waiting.value?.users ?? []).map((user) => ({
    key: user.user_id,
    label: user.display_name,
    detail: [user.username ? `@${user.username}` : '', t('admin.signedUp', { when: when(user.requested_at) })]
      .filter(Boolean)
      .join(' · '),
    path: `users/${user.user_id}`,
  })),
  businesses: (waiting.value?.businesses ?? []).map((business) => ({
    key: business.business_id,
    label: business.name,
    detail: when(business.requested_at),
    path: `businesses/${business.business_id}`,
  })),
  members: (waiting.value?.members ?? []).map((member) => ({
    key: `${member.business_id}/${member.user_id}`,
    label: member.display_name,
    detail: `→ ${member.business_name} · ${when(member.requested_at)}`,
    path: `members/${member.business_id}/${member.user_id}`,
  })),
}))
const kinds = computed(() =>
  (['people', 'businesses', 'members'] as Kind[]).map((value) => ({
    value,
    label: `${t(`admin.${value}`)} ${lists.value[value].length}`,
  })),
)
const shown = computed(() => lists.value[kind.value])
const EMPTY_KEYS: Record<Kind, string> = {
  people: 'admin.emptyPeople',
  businesses: 'admin.emptyBusinesses',
  members: 'admin.emptyMembers',
}
const pendingCount = computed(
  () => lists.value.people.length + lists.value.businesses.length + lists.value.members.length,
)
// The admin's own account can be waiting too: they still review everyone else (D23).
const isSelfWaiting = computed(() => session.me?.status === 'pending')

async function load(): Promise<void> {
  const [queue, people] = await Promise.all([
    getJson<Approvals>('/api/admin/approvals'),
    getJson<{ people: ApprovedPerson[]; newest_version: number }>('/api/admin/people'),
  ])
  waiting.value = queue
  approved.value = people
}

async function decide(path: string, approve: boolean): Promise<void> {
  busyPath.value = path
  try {
    await postJson(`/api/admin/approvals/${path}`, { approve })
    await load()
    emit('decided')
  } finally {
    busyPath.value = ''
  }
}

// One at a time, so a refusal stops the rest and the list shows what's left.
async function approveAll(): Promise<void> {
  busyPath.value = 'all'
  try {
    for (const item of shown.value) await postJson(`/api/admin/approvals/${item.path}`, { approve: true })
    await load()
    emit('decided')
  } finally {
    busyPath.value = ''
  }
}

onMounted(load)
</script>

<template>
  <div class="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] xl:gap-11">
    <div class="flex flex-col gap-7">
      <p v-if="isSelfWaiting" class="m-0 rounded-xl border border-plum bg-card px-4 py-3 text-base" role="status">
        {{ $t('admin.selfWaiting') }}
      </p>
      <div v-if="waiting" class="flex flex-col gap-0.5">
        <span class="text-sm text-muted">{{ $t('admin.pending') }}</span>
        <span class="text-4xl font-semibold tracking-[-0.01em] text-plum-ink">{{ pendingCount }}</span>
        <span class="text-sm text-muted">
          {{
            $t('admin.pendingSummary', {
              people: lists.people.length,
              businesses: lists.businesses.length,
              members: lists.members.length,
            })
          }}
        </span>
      </div>
      <section class="flex flex-col gap-3.5">
        <SectionHead :title="$t('admin.queue')" />
        <LoadingBlock v-if="!waiting" kind="rows" :rows="3" />
        <div v-else class="flex flex-wrap items-center gap-3">
          <SegmentedControl v-model="kind" class="max-md:w-full" :options="kinds" :label="$t('admin.queue')" stretch />
          <button
            v-if="shown.length"
            class="flex items-center gap-1.5 text-[15px] whitespace-nowrap text-plum-ink sm:ml-auto"
            :disabled="Boolean(busyPath)"
            @click="approveAll"
          >
            <BusyLabel
              :busy="busyPath === 'all'"
              :label="$t('admin.approveAll', { n: shown.length })"
              :busy-label="$t('loading.approving')"
            />
          </button>
        </div>
        <ApprovalList
          v-if="waiting"
          :items="shown"
          :busy-path="busyPath"
          :empty-text="$t(EMPTY_KEYS[kind])"
          @decide="decide"
        />
      </section>
    </div>
    <section class="flex flex-col gap-3.5">
      <SectionHead :title="$t('admin.approved', { n: approved?.people.length ?? 0 })" />
      <LoadingBlock v-if="!approved" kind="rows" :rows="4" />
      <p v-else-if="!approved.people.length" class="m-0 text-muted">{{ $t('admin.noneApproved') }}</p>
      <ApprovedPeople v-else :people="approved.people" :newest-version="approved.newest_version" />
    </section>
  </div>
</template>
