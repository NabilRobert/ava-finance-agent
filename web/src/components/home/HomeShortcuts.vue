<script setup lang="ts">
// Home's shortcuts. Personal: add an entry (plum), ask Ava, insights. In a business's
// view: note a sale, note a cost, invite members. On a phone, three equal columns with
// the short labels. isFirstRun (Home before the first entry, board DesktopEmpty): only add,
// breathing to draw the eye, and ask; there are no insights yet. isFrozen: the account is
// paused (D102), so the shortcuts into Add and Ask go (lib/pages.ts: isPathOpen).
import { ChartColumn, MessageSquare, Minus, Plus, UserPlus } from 'lucide-vue-next'
import { computed } from 'vue'
import { isPathOpen } from '@/lib/pages'

const props = defineProps<{ isBusiness: boolean; isFirstRun?: boolean; isFrozen?: boolean }>()
const allShortcuts = computed(() =>
  props.isBusiness
    ? [
        { to: '/add', label: 'home.business.sale', short: 'home.business.saleShort', icon: Plus, isMain: true },
        { to: '/add', label: 'home.business.cost', short: 'home.business.costShort', icon: Minus, isMain: false },
        {
          to: '/businesses',
          label: 'home.business.invite',
          short: 'home.business.inviteShort',
          icon: UserPlus,
          isMain: false,
        },
      ]
    : [
        { to: '/add', label: 'home.addEntry', short: 'nav.add', icon: Plus, isMain: true },
        { to: '/ask', label: 'home.askAva', short: 'nav.ask', icon: MessageSquare, isMain: false },
        { to: '/insights', label: 'nav.insights', short: 'nav.insights', icon: ChartColumn, isMain: false },
      ].slice(0, props.isFirstRun ? 2 : undefined),
)
const shortcuts = computed(() => allShortcuts.value.filter((each) => isPathOpen(each.to, props.isFrozen === true)))
</script>

<template>
  <nav class="grid grid-cols-3 gap-2 sm:flex sm:flex-wrap sm:gap-3">
    <RouterLink
      v-for="shortcut in shortcuts"
      :key="shortcut.label"
      :to="shortcut.to"
      class="btn no-underline max-sm:h-[42px] max-sm:rounded-[14px] max-sm:px-2 max-sm:text-sm"
      :class="shortcut.isMain ? ['btn-plum', { 'dc-breathe': isFirstRun }] : 'btn-quiet'"
    >
      <component :is="shortcut.icon" class="size-[18px] shrink-0" aria-hidden="true" />
      <span class="sm:hidden">{{ $t(shortcut.short) }}</span
      ><span class="max-sm:hidden">{{ $t(shortcut.label) }}</span>
    </RouterLink>
  </nav>
</template>
