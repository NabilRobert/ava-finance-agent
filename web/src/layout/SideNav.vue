<script setup lang="ts">
// The desktop sidebar: the wordmark, whose entries are shown, the pages, and at its foot
// the language, About, the person and signing out. It stays one window tall and in place
// (sticky), so its foot sits at the window's bottom on every page, however long the page.
import { BookOpen, Languages, LogOut, Sparkles } from 'lucide-vue-next'
import type { Page } from '@/lib/pages'
import { handle } from '@/lib/person'
import { session, signOut } from '@/lib/session'
import { openWhatsNew } from '@/lib/whatsNew'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import AvaWordmark from '@/components/brand/AvaWordmark.vue'
import LangSwitch from './LangSwitch.vue'
import ScopeSwitch from './ScopeSwitch.vue'

// badges: a count beside a page's name (the admin's new reports, D98, and the proofs that wait
// on Pembayaran, D141); none shows at 0.
defineProps<{ pages: Page[]; showScope: boolean; badges?: Partial<Record<string, number>> }>()
const emit = defineEmits<{ 'signed-out': [] }>()

async function leave(): Promise<void> {
  await signOut()
  emit('signed-out')
}
</script>

<template>
  <aside
    class="hidden w-[280px] shrink-0 flex-col gap-[26px] border-r border-line bg-card px-5 py-7 md:sticky md:top-0 md:flex md:h-dvh md:overflow-y-auto"
    aria-label="Yosan"
  >
    <RouterLink to="/" class="pl-1.5 text-brand-ink no-underline"><AvaWordmark size="lg" /></RouterLink>
    <div v-if="showScope" class="flex flex-col gap-2 px-1.5">
      <span class="kicker">{{ $t('shell.showing') }}</span>
      <ScopeSwitch />
    </div>
    <nav class="flex flex-col gap-1" :aria-label="$t('shell.pages')">
      <RouterLink
        v-for="item in pages"
        :key="item.name"
        :to="item.path"
        class="side-link flex h-11 items-center gap-3 rounded-[14px] px-3.5 text-[15px] font-medium text-ink no-underline hover:bg-sunk"
        :exact-active-class="'!bg-brand !text-on-brand !font-bold shadow-[0_3px_0_var(--color-ledge-brand)]'"
      >
        <component :is="item.icon" class="size-5" aria-hidden="true" />
        {{ $t(item.label) }}
        <span
          v-if="badges?.[item.name]"
          class="ml-auto rounded-full bg-neg px-2 py-0.5 text-[12px] font-bold text-card"
          :data-test="`badge-${item.name}`"
          >{{ badges[item.name] }}</span
        >
      </RouterLink>
    </nav>
    <div class="mt-auto flex flex-col gap-3.5 px-1.5 text-sm text-muted">
      <div class="flex items-center justify-between">
        <span class="flex items-center gap-2">
          <Languages class="size-4" aria-hidden="true" />{{ $t('shell.language') }}
        </span>
        <LangSwitch />
      </div>
      <RouterLink
        to="/about"
        class="flex items-center gap-2 text-muted no-underline hover:text-ink"
        exact-active-class="!text-brand-ink font-semibold"
      >
        <BookOpen class="size-4" aria-hidden="true" />{{ $t('nav.about') }}
      </RouterLink>
      <button
        type="button"
        class="flex items-center gap-2 text-left font-medium text-muted hover:text-ink"
        data-test="open-whats-new"
        @click="openWhatsNew"
      >
        <Sparkles class="size-4" aria-hidden="true" />{{ $t('whatsNew.open') }}
      </button>
      <RouterLink
        v-if="session.me?.display_name"
        to="/account"
        class="-mx-2 flex items-center gap-2.5 rounded-[14px] bg-sunk p-2 text-ink no-underline"
        data-test="sidebar-person"
      >
        <PersonAvatar :name="session.me.display_name" size="sm" />
        <span class="flex min-w-0 flex-col">
          <span class="truncate text-[15px] font-bold">{{ session.me.display_name }}</span>
          <span v-if="session.me.username" class="truncate text-[13px] text-muted">{{
            handle(session.me.username)
          }}</span>
        </span>
      </RouterLink>
      <button
        class="flex items-center gap-2 text-left font-medium text-muted hover:text-neg"
        data-test="sidebar-sign-out"
        @click="leave"
      >
        <LogOut class="size-4" aria-hidden="true" />{{ $t('common.signOut') }}
      </button>
    </div>
  </aside>
</template>
