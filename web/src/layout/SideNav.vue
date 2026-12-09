<script setup lang="ts">
// The desktop sidebar: the wordmark, whose entries are shown, the pages, and at its foot
// the language, About, the person and signing out. It stays one window tall and in place
// (sticky), so its foot sits at the window's bottom on every page, however long the page.
import { BookOpen, Languages, LogOut, Sparkles } from 'lucide-vue-next'
import type { Page } from '@/lib/pages'
import { handle } from '@/lib/person'
import { session, signOut } from '@/lib/session'
import { openWhatsNew } from '@/lib/whatsNew'
import PersonAvatar from '@/components/PersonAvatar.vue'
import AvaWordmark from '@/components/AvaWordmark.vue'
import LangSwitch from './LangSwitch.vue'
import ScopeSwitch from './ScopeSwitch.vue'

defineProps<{ pages: Page[]; showScope: boolean }>()
const emit = defineEmits<{ 'signed-out': [] }>()

async function leave(): Promise<void> {
  await signOut()
  emit('signed-out')
}
</script>

<template>
  <aside
    class="hidden w-60 shrink-0 flex-col gap-7 border-r border-line bg-page px-5 pt-8 pb-6 md:sticky md:top-0 md:flex md:h-dvh md:overflow-y-auto"
    aria-label="Yosan"
  >
    <RouterLink to="/" class="pl-3 text-brand-ink no-underline"><AvaWordmark size="lg" /></RouterLink>
    <div v-if="showScope" class="flex flex-col gap-1.5 px-3">
      <span class="text-[13px] tracking-[0.06em] text-muted uppercase">{{ $t('shell.showing') }}</span>
      <ScopeSwitch />
    </div>
    <nav class="flex flex-col gap-0.5" aria-label="Pages">
      <RouterLink
        v-for="item in pages"
        :key="item.name"
        :to="item.path"
        class="flex h-[42px] items-center gap-3 rounded-xs px-3 text-[17px] text-ink no-underline hover:bg-sunk"
        :exact-active-class="'!bg-brand !text-on-brand font-semibold'"
      >
        <component :is="item.icon" class="size-5" aria-hidden="true" />
        {{ $t(item.label) }}
      </RouterLink>
    </nav>
    <div class="mt-auto flex flex-col gap-3.5 px-3">
      <div class="flex items-center justify-between">
        <span class="flex items-center gap-2 text-[15px] text-muted">
          <Languages class="size-4" aria-hidden="true" />{{ $t('shell.language') }}
        </span>
        <LangSwitch />
      </div>
      <RouterLink
        to="/about"
        class="flex items-center gap-2 text-[15px] text-muted no-underline hover:text-ink"
        exact-active-class="!text-brand-ink font-semibold"
      >
        <BookOpen class="size-4" aria-hidden="true" />{{ $t('nav.about') }}
      </RouterLink>
      <button
        type="button"
        class="flex items-center gap-2 text-left text-[15px] text-muted hover:text-ink"
        data-test="open-whats-new"
        @click="openWhatsNew"
      >
        <Sparkles class="size-4" aria-hidden="true" />{{ $t('whatsNew.open') }}
      </button>
      <RouterLink
        v-if="session.me?.display_name"
        to="/account"
        class="-mx-1 flex items-center gap-2.5 rounded-xs px-1 py-1 text-ink no-underline hover:bg-sunk"
        data-test="sidebar-person"
      >
        <PersonAvatar :name="session.me.display_name" size="sm" />
        <span class="flex min-w-0 flex-col">
          <span class="truncate text-base font-semibold">{{ session.me.display_name }}</span>
          <span v-if="session.me.username" class="truncate text-sm text-muted">{{ handle(session.me.username) }}</span>
        </span>
      </RouterLink>
      <button
        class="flex items-center gap-2 text-left text-[15px] text-muted hover:text-neg"
        data-test="sidebar-sign-out"
        @click="leave"
      >
        <LogOut class="size-4" aria-hidden="true" />{{ $t('common.signOut') }}
      </button>
    </div>
  </aside>
</template>
