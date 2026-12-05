<script setup lang="ts">
// The shortcuts on Home: add an entry, ask Ava, see the trends.
import { ChartColumn, MessageCircle, Plus } from 'lucide-vue-next'

const ACTIONS = [
  { to: '/add', label: 'Add entry', icon: Plus },
  { to: '/ask', label: 'Ask Ava', icon: MessageCircle },
  { to: '/insights', label: 'Insights', icon: ChartColumn },
]
</script>

<template>
  <nav class="grid grid-cols-3 gap-3" aria-label="Shortcuts">
    <RouterLink
      v-for="action in ACTIONS"
      :key="action.to"
      :to="action.to"
      class="flex flex-col items-center gap-2 rounded-2xl border border-line bg-card p-3 text-sm hover:border-plum"
    >
      <span class="grid size-10 place-items-center rounded-full bg-plum/15 text-plum dark:text-mint">
        <component :is="action.icon" class="size-5" aria-hidden="true" />
      </span>
      {{ action.label }}
    </RouterLink>
  </nav>
</template>
