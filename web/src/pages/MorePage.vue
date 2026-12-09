<script setup lang="ts">
// On a phone, the pages that don't fit the bottom bar, each with a line about it, then the
// language and signing out. The admin sees how many are waiting, with a plum count.
import { ChevronRight, Languages, LogOut, Sparkles } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson } from '@/lib/api'
import { MORE, pagesFor } from '@/lib/pages'
import { handle } from '@/lib/person'
import { session, signOut } from '@/lib/session'
import { openWhatsNew } from '@/lib/whatsNew'
import type { Approvals } from '@/lib/types'
import LangSwitch from '@/layout/LangSwitch.vue'

const emit = defineEmits<{ 'signed-out': [] }>()
const { t } = useI18n()
const waitingCount = ref(0) // for the admin: people, businesses and members waiting
const viewer = computed(() => ({
  isApproved: session.me?.status === 'approved',
  isAdmin: Boolean(session.me?.is_admin),
}))
const pages = computed(() => pagesFor(viewer.value, MORE))

// Pages whose row note is a fixed message.
const FIXED_NOTES: Record<string, string> = {
  insights: 'more.insightsNote',
  about: 'more.aboutNote',
  activity: 'activity.moreNote',
}

function businessesNote(): string {
  const [first] = session.businesses
  const pending = session.businesses.filter(
    (b) => b.business_status !== 'approved' || b.membership_status !== 'approved',
  ).length
  if (!first) return t('businesses.none')
  return pending ? t('more.businessesNote', { name: first.name, n: pending }) : first.name
}

function noteFor(name: string): string {
  const fixed = FIXED_NOTES[name]
  if (fixed) return t(fixed)
  if (name === 'account') return handle(session.me?.username) ?? t('shell.telegram')
  if (name === 'admin') return t('more.adminNote', { n: waitingCount.value })
  return name === 'businesses' ? businessesNote() : ''
}

async function leave(): Promise<void> {
  await signOut()
  emit('signed-out')
}

onMounted(async () => {
  if (!viewer.value.isAdmin) return
  const waiting = await getJson<Approvals>('/api/admin/approvals')
  waitingCount.value = waiting.users.length + waiting.businesses.length + waiting.members.length
})
</script>

<template>
  <div>
    <!-- One block for every row: as direct children of the page, each row got its own page-coloured
         backing (pattern.css), whose halo covered the bottom of the row above it. -->
    <div class="flex flex-col">
      <RouterLink
        v-for="page in pages"
        :key="page.name"
        :to="page.path"
        class="flex min-h-[58px] items-center gap-3.5 border-b border-line bg-none py-2 text-ink no-underline"
      >
        <component :is="page.icon" class="size-5 text-brand-ink" aria-hidden="true" />
        <span class="flex min-w-0 flex-1 flex-col">
          <span class="text-[17px]">{{ $t(page.label) }}</span>
          <span v-if="noteFor(page.name)" class="truncate text-sm text-muted">{{ noteFor(page.name) }}</span>
        </span>
        <span
          v-if="page.name === 'admin' && waitingCount"
          class="grid h-6 min-w-6 place-items-center rounded-full bg-plum px-1.5 text-xs font-semibold text-on-accent"
          >{{ waitingCount }}</span
        >
        <ChevronRight class="size-4 text-muted" aria-hidden="true" />
      </RouterLink>
      <button
        type="button"
        class="flex min-h-[58px] items-center gap-3.5 border-b border-line text-left text-[17px]"
        data-test="open-whats-new"
        @click="openWhatsNew"
      >
        <Sparkles class="size-5 text-brand-ink" aria-hidden="true" />
        <span class="flex-1">{{ $t('whatsNew.open') }}</span>
        <ChevronRight class="size-4 text-muted" aria-hidden="true" />
      </button>
      <div class="flex min-h-[58px] items-center gap-3.5 border-b border-line">
        <Languages class="size-5 text-brand-ink" aria-hidden="true" />
        <span class="flex-1 text-[17px]">{{ $t('shell.language') }}</span>
        <LangSwitch />
      </div>
      <button class="flex min-h-[58px] items-center gap-3.5 text-left text-[17px] text-neg" @click="leave">
        <LogOut class="size-5" aria-hidden="true" />{{ $t('common.signOut') }}
      </button>
    </div>
  </div>
</template>
