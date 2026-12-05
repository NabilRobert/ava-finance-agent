<script setup lang="ts">
// The admin console (D23): everyone and everything waiting for approval, by kind, with
// Approve all. Only the admin's Telegram account can open it; the server checks that,
// not this page.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson, postJson } from '@/lib/api'
import { shortDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import type { Approvals } from '@/lib/types'
import ApprovalList, { type Waiting } from '@/components/ApprovalList.vue'
import BusyLabel from '@/components/BusyLabel.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import SectionHead from '@/components/SectionHead.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

type Kind = 'people' | 'businesses' | 'members'

const emit = defineEmits<{ decided: [] }>()
const { t, locale } = useI18n()
const waiting = ref<Approvals | null>(null)
const kind = ref<Kind>('people')
const busyPath = ref('') // a decision on its way: an item's path, or 'all'

const when = (requestedAt: string): string => shortDate(requestedAt.slice(0, 10), locale.value as Lang)
const lists = computed<Record<Kind, Waiting[]>>(() => ({
  people: (waiting.value?.users ?? []).map((user) => ({
    key: user.user_id,
    label: user.display_name,
    detail: [user.username ? `@${user.username}` : '', when(user.requested_at)].filter(Boolean).join(' · '),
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

async function load(): Promise<void> {
  waiting.value = await getJson<Approvals>('/api/admin/approvals')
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
  <section class="flex max-w-[760px] flex-col gap-3.5">
    <SectionHead :title="$t('admin.queue')" />
    <LoadingBlock v-if="!waiting" kind="rows" :rows="3" />
    <div v-else class="flex flex-wrap items-center gap-3">
      <SegmentedControl v-model="kind" :options="kinds" :label="$t('admin.queue')" />
      <button
        v-if="shown.length > 1"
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
    <ApprovalList v-if="waiting" :items="shown" :busy-path="busyPath" @decide="decide" />
  </section>
</template>
