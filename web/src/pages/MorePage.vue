<script setup lang="ts">
// On a phone, the pages that don't fit the bottom bar, then the language and signing out.
import { ChevronRight, LogOut } from 'lucide-vue-next'
import { computed } from 'vue'
import { postJson } from '@/lib/api'
import { MORE, pagesFor } from '@/lib/pages'
import { session } from '@/lib/session'
import LangSwitch from '@/layout/LangSwitch.vue'

const NOTES: Record<string, string> = { insights: 'more.insightsNote', about: 'more.aboutNote' }

const emit = defineEmits<{ 'signed-out': [] }>()
const pages = computed(() =>
  pagesFor({ isApproved: session.me?.status === 'approved', isAdmin: Boolean(session.me?.is_admin) }, MORE),
)

async function signOut(): Promise<void> {
  await postJson('/api/logout')
  emit('signed-out')
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <ul class="m-0 list-none overflow-hidden rounded-xs border border-line bg-card p-0">
      <li v-for="(page, index) in pages" :key="page.name" :class="index ? 'border-t border-line' : ''">
        <RouterLink :to="page.path" class="flex items-center gap-3.5 px-4 py-3.5 text-ink no-underline">
          <component :is="page.icon" class="size-5 text-brand-ink" aria-hidden="true" />
          <span class="flex flex-1 flex-col">
            <span class="text-[17px]">{{ $t(page.label) }}</span>
            <span v-if="NOTES[page.name]" class="text-sm text-muted">{{ $t(NOTES[page.name] ?? '') }}</span>
          </span>
          <ChevronRight class="size-4 text-muted" aria-hidden="true" />
        </RouterLink>
      </li>
    </ul>
    <div class="flex items-center justify-between border-y border-line py-3">
      <span class="text-[17px]">{{ $t('shell.language') }}</span>
      <LangSwitch />
    </div>
    <button class="btn btn-quiet w-fit" @click="signOut">
      <LogOut class="size-4" aria-hidden="true" />{{ $t('common.signOut') }}
    </button>
  </div>
</template>
