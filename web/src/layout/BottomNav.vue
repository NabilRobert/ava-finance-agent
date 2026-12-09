<script setup lang="ts">
// The phone's bottom bar: four pages, and in the middle the raised round + in the accent
// colour to add an entry. More stays lit on the pages it lists. The + presses to .86 and
// turns a quarter (motion.css).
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
    class="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 items-start rounded-t-[28px] bg-card px-1 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] shadow-[0_-6px_24px_rgb(17_23_58/0.08)] md:hidden"
    :aria-label="$t('shell.pages')"
  >
    <template v-for="item in pages" :key="item.name">
      <div v-if="item.name === 'add'" class="flex justify-center">
        <RouterLink
          :to="item.path"
          :aria-label="$t(item.label)"
          class="add-tab -mt-[30px] grid size-[60px] place-items-center rounded-full border-4 border-page bg-plum text-on-accent shadow-[0_8px_20px_color-mix(in_srgb,var(--color-plum)_40%,transparent)]"
        >
          <component :is="item.icon" class="size-[26px]" aria-hidden="true" />
        </RouterLink>
      </div>
      <RouterLink
        v-else
        :to="item.path"
        :aria-label="$t(item.label)"
        class="flex flex-col items-center gap-1 text-xs no-underline"
        :class="isCurrent(item) ? 'font-bold text-brand-ink' : 'font-medium text-muted'"
        :aria-current="isCurrent(item) ? 'page' : undefined"
      >
        <component :is="item.icon" class="size-[22px]" aria-hidden="true" />
        <span>{{ $t(item.label) }}</span>
      </RouterLink>
    </template>
  </nav>
</template>
