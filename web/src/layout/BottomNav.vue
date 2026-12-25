<script setup lang="ts">
// The phone's bottom bar: four pages, and in the middle the raised round button in the
// accent colour for Ask (BOTTOM_BAR_RAISED). More stays lit on the pages it lists. The round
// button presses to .86 (motion.css). While frozen (D102) Ask is closed: four columns.
import { useRoute } from 'vue-router'
import { BOTTOM_BAR_RAISED, MORE, type Page } from '@/lib/pages'

defineProps<{ pages: Page[] }>()
const route = useRoute()

function isCurrent(item: Page): boolean {
  if (route.name === item.name) return true
  return item.name === 'more' && MORE.includes(String(route.name))
}
</script>

<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-10 grid items-start rounded-t-[28px] bg-card px-1 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] shadow-[0_-6px_24px_rgb(17_23_58/0.08)] md:hidden"
    :class="pages.length > 4 ? 'grid-cols-5' : 'grid-cols-4'"
    :aria-label="$t('shell.pages')"
    data-test="bottom-bar"
  >
    <template v-for="item in pages" :key="item.name">
      <div v-if="item.name === BOTTOM_BAR_RAISED" class="flex justify-center">
        <RouterLink
          :to="item.path"
          :aria-label="$t(item.label)"
          :aria-current="isCurrent(item) ? 'page' : undefined"
          :data-test="`raised-${item.name}`"
          class="raised-tab -mt-[30px] grid size-[60px] place-items-center rounded-full border-4 border-page bg-plum text-on-accent shadow-(--shadow-accent)"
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
