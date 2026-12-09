<script setup lang="ts">
// The phone's bottom bar: four pages, and in the middle a round plum + to add an entry.
// More stays lit on the pages it lists. The + is a stamp: a ledge under it, a quarter
// turn on hover, pressed flat (200ms, a little overshoot).
import { useRoute } from 'vue-router'
import { MORE, type Page } from '@/lib/pages'

defineProps<{ pages: Page[] }>()
const route = useRoute()

function isCurrent(item: Page): boolean {
  if (route.name === item.name) return true
  return item.name === 'more' && MORE.includes(String(route.name))
}
</script>

<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 items-center border-t border-line bg-card px-2 pt-1.5 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:hidden"
    aria-label="Pages"
  >
    <template v-for="item in pages" :key="item.name">
      <div v-if="item.name === 'add'" class="flex justify-center">
        <RouterLink
          :to="item.path"
          :aria-label="$t(item.label)"
          class="-mt-[22px] grid size-14 place-items-center rounded-full bg-plum text-on-accent shadow-[0_3px_0_var(--color-ledge-plum)] transition-all duration-200 ease-[cubic-bezier(0.34,1.56,0.64,1)] hover:rotate-90 active:translate-y-0.5 active:rotate-90 active:shadow-none"
        >
          <component :is="item.icon" class="size-7" aria-hidden="true" />
        </RouterLink>
      </div>
      <RouterLink
        v-else
        :to="item.path"
        :aria-label="$t(item.label)"
        class="flex h-[52px] flex-col items-center justify-center gap-[3px] text-xs no-underline"
        :class="isCurrent(item) ? 'font-semibold text-brand-ink' : 'text-muted'"
        :aria-current="isCurrent(item) ? 'page' : undefined"
      >
        <component :is="item.icon" class="size-5" aria-hidden="true" />
        <span>{{ $t(item.label) }}</span>
      </RouterLink>
    </template>
  </nav>
</template>
